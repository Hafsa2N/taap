"""Online association of detections to persistent objects.

A detection is a measurement; an object is our CLAIM that a set of detections came from
one physical source. The claim is a decision, so every decision is recorded with the
candidates it was chosen from — including the rejected ones.

Rule, applied to detections in time order (so association at time t uses only detections
before t — the Phase 7 causality rule holds by construction):

    d_norm = distance to object centroid / sqrt(footprint area of the detection)
    candidates = objects with d_norm < threshold
      0 -> new PROVISIONAL object
      1 -> attach
      2+ -> attach to the smallest d_norm, flag ambiguous, store all candidates

Why d_norm and not a fixed radius: an edge-of-swath VIIRS pixel (~750 m) is genuinely less
precise than a nadir one (~375 m), and a MODIS pixel is coarser still.

Candidate search: the plan says "H3 cell + 6 neighbours". That only guarantees ~0.9 km of
search distance at r8, while d_norm < 3 reaches ~1.1 km for VIIRS and ~6.6 km for a large
MODIS footprint. A metric grid searched to the detection's own radius is used instead. Object
identity is still reported at H3 r8 (the cell of the centroid).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import h3
import numpy as np
import pandas as pd

EARTH_R = 6371000.0
MIN_FOOTPRINT_KM2 = 0.05


def d_norm(distance_m, footprint_km2):
    """Distance divided by the square root of footprint area."""
    return distance_m / np.sqrt(np.maximum(footprint_km2, MIN_FOOTPRINT_KM2) * 1e6)


def _haversine(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 2 * EARTH_R * np.arcsin(np.sqrt(a))


@dataclass
class _Obj:
    sw: float = 0.0          # sum of weights (1 / footprint)
    slat: float = 0.0
    slon: float = 0.0
    n: int = 0
    cell: tuple = ()

    @property
    def lat(self):
        return self.slat / self.sw

    @property
    def lon(self):
        return self.slon / self.sw


@dataclass
class Associator:
    threshold: float = 3.0
    grid_m: float = 1000.0
    cos_lat: float = np.cos(np.radians(23.0))   # most poleward latitude of the AOI (safe side)
    objs: list = field(default_factory=list)
    grid: dict = field(default_factory=lambda: defaultdict(set))

    def _cell(self, lat, lon):
        return (int(np.floor(np.radians(lon) * EARTH_R * self.cos_lat / self.grid_m)),
                int(np.floor(np.radians(lat) * EARTH_R / self.grid_m)))

    def _candidates(self, lat, lon, fp):
        radius = self.threshold * np.sqrt(max(fp, MIN_FOOTPRINT_KM2) * 1e6)
        k = int(np.ceil(radius / self.grid_m))
        cx, cy = self._cell(lat, lon)
        ids = [i for dx in range(-k, k + 1) for dy in range(-k, k + 1) for i in self.grid.get((cx + dx, cy + dy), ())]
        if not ids:
            return []
        ids = np.fromiter(ids, int)
        olat = np.array([self.objs[i].lat for i in ids])
        olon = np.array([self.objs[i].lon for i in ids])
        dn = d_norm(_haversine(lat, lon, olat, olon), fp)
        keep = dn < self.threshold
        order = np.argsort(dn[keep], kind="stable")
        return list(zip(ids[keep][order].tolist(), dn[keep][order].tolist()))

    def _add(self, oid, lat, lon, fp):
        o = self.objs[oid]
        w = 1.0 / max(fp, MIN_FOOTPRINT_KM2)
        o.sw += w; o.slat += w * lat; o.slon += w * lon; o.n += 1
        new_cell = self._cell(o.lat, o.lon)
        if new_cell != o.cell:                    # centroid moved: keep the index honest
            if o.cell:
                self.grid[o.cell].discard(oid)
            self.grid[new_cell].add(oid)
            o.cell = new_cell

    def step(self, lat: float, lon: float, fp: float) -> dict:
        fp = fp if np.isfinite(fp) else 0.5        # missing footprint: assume a mid-swath VIIRS-ish pixel
        cands = self._candidates(lat, lon, fp)
        if not cands:
            oid = len(self.objs)
            self.objs.append(_Obj())
            self._add(oid, lat, lon, fp)
            return {"object_id": oid, "created": True, "d_norm": np.nan, "n_candidates": 0,
                    "margin": np.nan, "candidates": ""}
        oid, dn = cands[0]
        self._add(oid, lat, lon, fp)
        return {"object_id": oid, "created": False, "d_norm": dn, "n_candidates": len(cands),
                "margin": cands[1][1] - dn if len(cands) > 1 else np.nan,   # d2 - d1
                "candidates": ";".join(f"{i}:{d:.3f}" for i, d in cands)}   # chosen first, rejected after


def associate(det: pd.DataFrame, threshold: float = 3.0, grid_m: float = 1000.0) -> pd.DataFrame:
    """Assign every detection to an object. Returns one row per detection (same order as input)."""
    secs = ((det["ts_utc"] - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)).to_numpy()
    pos = np.lexsort((det["det_id"].to_numpy().astype(str), secs))   # time order; det_id breaks ties
    lat_max = float(det["latitude"].abs().max()) if len(det) else 0.0
    a = Associator(threshold=threshold, grid_m=grid_m, cos_lat=np.cos(np.radians(lat_max)))
    lat, lon, fp = (det[c].to_numpy(float) for c in ("latitude", "longitude", "footprint_km2"))
    rows = [None] * len(det)
    for p in pos:
        rows[p] = a.step(lat[p], lon[p], fp[p])
    out = pd.DataFrame(rows, index=det.index)
    out.insert(0, "det_id", det["det_id"].to_numpy())
    return out


def ambiguous_flags(assign: pd.DataFrame, eps: float | None) -> pd.Series:
    """Is the choice between the best and second-best candidate within positional noise?

    If the reported position can be off by eps footprint widths, every candidate's d_norm can move
    by at most eps (triangle inequality; d_norm is distance / a fixed footprint width). The best
    and second-best can therefore swap only if d2 - d1 < 2 * eps. So the rule is on the difference
    of d_norms, not their ratio, and eps is a measured quantity (single-source positional noise),
    not a target rate. With eps unset (None), falls back to "had 2+ candidates" and callers must
    treat the flag as uncalibrated.
    """
    if eps is None:
        return assign["n_candidates"] > 1
    return assign["margin"].lt(2 * eps).fillna(False)


def object_table(det: pd.DataFrame, assign: pd.DataFrame, res: int = 8, eps: float | None = None) -> pd.DataFrame:
    """Static per-object summary over ALL assigned detections (not as-of; see lifecycle.as_of)."""
    d = det[["det_id", "latitude", "longitude", "ts_utc", "satellite", "sensor_family", "footprint_km2"]].copy()
    d["object_id"] = assign["object_id"].to_numpy()
    d["ambiguous"] = ambiguous_flags(assign, eps).to_numpy()
    d["w"] = 1.0 / d["footprint_km2"].fillna(0.5).clip(lower=MIN_FOOTPRINT_KM2)
    d["wlat"], d["wlon"] = d["w"] * d["latitude"], d["w"] * d["longitude"]
    g = d.groupby("object_id")
    t = pd.DataFrame({
        "n_det": g.size(),
        "lat": g["wlat"].sum() / g["w"].sum(),
        "lon": g["wlon"].sum() / g["w"].sum(),
        "first_ts": g["ts_utc"].min(),
        "last_ts": g["ts_utc"].max(),
        "n_satellites": g["satellite"].nunique(),
        "frac_viirs": g["sensor_family"].apply(lambda s: (s == "VIIRS").mean()),
        "median_footprint_km2": g["footprint_km2"].median(),
        "frac_ambiguous": g["ambiguous"].mean(),
    })
    # Within-object spread: weighted RMS distance of members from the centroid, in footprint widths.
    # One source gives ~geolocation noise (< 1); two sources merged under one footprint give more.
    # This is how a merge that association cannot prevent is kept visible.
    d = d.join(t[["lat", "lon"]].rename(columns={"lat": "clat", "lon": "clon"}), on="object_id")
    d["r2"] = _haversine(d["latitude"], d["longitude"], d["clat"], d["clon"]) ** 2
    rms = np.sqrt((d["w"] * d["r2"]).groupby(d["object_id"]).sum() / d.groupby("object_id")["w"].sum())
    t["spread_m"] = rms
    t["spread_norm"] = rms / np.sqrt(t["median_footprint_km2"].fillna(0.5).clip(lower=MIN_FOOTPRINT_KM2) * 1e6)
    t["h3_r8"] = [h3.latlng_to_cell(a, b, res) for a, b in zip(t["lat"], t["lon"])]
    return t
