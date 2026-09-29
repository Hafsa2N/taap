"""Object lifecycle, resolution class — all computed AS OF a time T from detections at or before T.

States are derived from history rather than stored as mutable flags, so "what did the system
think on date T" is always answerable and never uses the future.

    PROVISIONAL -> SOURCE     >= 20 distinct detection DAYS over >= 60 days, centroid stable
    PROVISIONAL -> EVENT      >= 3 detections within 72 h
    EVENT       -> SOURCE     same SOURCE rule (promotion upward is allowed; see below)
    PROVISIONAL -> EXPIRED    detections on a single day only, nothing for 90 days
    EVENT       -> TERMINATED quiet 7 days AT ADEQUATE COVERAGE
    SOURCE      -> RETIRED    quiet 180 days AT ADEQUATE COVERAGE (flag, never delete)

Interpretations of the plan (each is a choice; config.yaml holds the numbers):
  * Observations for SOURCE are distinct detection days, not pixels: one overpass over a
    3-pixel flare is one observation, not three.
  * EVENT -> SOURCE is allowed. Otherwise a flare seen on 3 consecutive days becomes an EVENT
    on day 3 and can never reach SOURCE. "No demotion" still holds: nothing moves downward.
  * TERMINATED / RETIRED need a coverage judgement. Until the Phase-4 ledger supplies one,
    `coverage_ok` is None and quiet objects stay EVENT/SOURCE with `quiet_unverified=True`.
    Absence we cannot trust never ends an object.
  * Centroid drift = distance between the precision-weighted centroid of the first k and the
    last k detections (k = min(10, n // 2)).
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from src.objects.associate import MIN_FOOTPRINT_KM2, _haversine, ambiguous_flags

DAY = 86400


def _secs(ts: pd.Series) -> np.ndarray:
    return ((ts - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)).to_numpy()


def history(det: pd.DataFrame, assign: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Per-detection cumulative state within each object, time-ordered.

    Row i describes the object as of its i-th detection. From this, the promotion time of each
    object into SOURCE / EVENT is the first row where the rule holds.
    """
    h = pd.DataFrame({
        "object_id": assign["object_id"].to_numpy(),
        "det_id": det["det_id"].to_numpy(),
        "t": _secs(det["ts_utc"]),
        "day": pd.to_datetime(det["date_ist"]).to_numpy(),
        "lat": det["latitude"].to_numpy(float),
        "lon": det["longitude"].to_numpy(float),
        "w": 1.0 / det["footprint_km2"].fillna(0.5).clip(lower=MIN_FOOTPRINT_KM2).to_numpy(),
        "ambiguous": ambiguous_flags(assign, cfg["resolution"].get("positional_noise_eps")).to_numpy(),
    }).sort_values(["object_id", "t", "det_id"], kind="stable").reset_index(drop=True)

    oid = h["object_id"].to_numpy()
    start = np.r_[True, oid[1:] != oid[:-1]]
    grp_start = np.maximum.accumulate(np.where(start, np.arange(len(h)), 0))
    i = np.arange(len(h)) - grp_start                      # index within object
    h["i"] = i
    t = h["t"].to_numpy()
    h["span_days"] = (t - t[grp_start]) / DAY
    new_day = start | (h["day"].to_numpy() != np.r_[h["day"].to_numpy()[:1], h["day"].to_numpy()[:-1]])
    h["n_days"] = pd.Series(new_day.astype(int)).groupby(oid).cumsum().to_numpy()

    # Drift via prefix sums: centroid of any window in O(1).
    w, lat, lon = h["w"].to_numpy(), h["lat"].to_numpy(), h["lon"].to_numpy()
    cw, cwl, cwn = (np.r_[0, np.cumsum(x)] for x in (w, w * lat, w * lon))
    k = np.minimum(10, (i + 1) // 2)
    g0, pos = grp_start, np.arange(len(h))
    a0, a1 = g0, g0 + k                                    # first k: [g0, g0+k)
    b0, b1 = pos + 1 - k, pos + 1                          # last k:  [pos-k+1, pos]
    with np.errstate(invalid="ignore", divide="ignore"):
        fl = (cwl[a1] - cwl[a0]) / (cw[a1] - cw[a0]); fn = (cwn[a1] - cwn[a0]) / (cw[a1] - cw[a0])
        ll = (cwl[b1] - cwl[b0]) / (cw[b1] - cw[b0]); ln = (cwn[b1] - cwn[b0]) / (cw[b1] - cw[b0])
    drift = np.where(k > 0, _haversine(fl, fn, ll, ln), 0.0)
    h["drift_m"] = np.nan_to_num(drift)

    lc = cfg["lifecycle"]
    h["source_ok"] = ((h["n_days"] >= lc["source_min_days"]) & (h["span_days"] >= lc["source_min_span_days"])
                      & (h["drift_m"] <= lc["source_max_drift_m"]))
    n_ev = lc["event_min_dets"]
    t_back = np.full(len(t), np.nan)
    t_back[n_ev - 1:] = t[:len(t) - (n_ev - 1)]
    h["event_ok"] = (i >= n_ev - 1) & ((t - t_back) <= lc["event_window_h"] * 3600)
    return h


def as_of(h: pd.DataFrame, T: pd.Timestamp, cfg: dict,
          coverage_ok: Callable[[np.ndarray, int, int], np.ndarray] | None = None) -> pd.DataFrame:
    """Object states using only detections at or before T."""
    lc = cfg["lifecycle"]
    tT = int((T - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1))
    past = h[h["t"] <= tT]
    g = past.groupby("object_id")
    o = pd.DataFrame({
        "n_det": g.size(), "n_days": g["n_days"].max(), "first_t": g["t"].min(), "last_t": g["t"].max(),
        "drift_m": g["drift_m"].last(), "frac_ambiguous": g["ambiguous"].mean(),
        "source_t": past[past["source_ok"]].groupby("object_id")["t"].min(),
        "event_t": past[past["event_ok"]].groupby("object_id")["t"].min(),
    })
    wsum = g["w"].sum()
    o["lat"] = (past["w"] * past["lat"]).groupby(past["object_id"]).sum() / wsum
    o["lon"] = (past["w"] * past["lon"]).groupby(past["object_id"]).sum() / wsum
    o["quiet_days"] = (tT - o["last_t"]) / DAY

    is_source, is_event = o["source_t"].notna(), o["event_t"].notna() & o["source_t"].isna()
    state = np.where(is_source, "SOURCE", np.where(is_event, "EVENT", "PROVISIONAL")).astype(object)
    expired = ~is_source & ~is_event & (o["n_days"] == 1) & (o["quiet_days"] >= lc["expire_days"])
    state[expired.to_numpy()] = "EXPIRED"

    quiet_src = is_source & (o["quiet_days"] >= lc["source_quiet_days"])
    quiet_evt = is_event & (o["quiet_days"] >= lc["event_quiet_days"])
    cov = None
    if coverage_ok is not None:
        cov = pd.Series(coverage_ok(o.index.to_numpy(), o["last_t"].to_numpy(), tT), index=o.index)
    if cov is not None:
        state[(quiet_src & cov).to_numpy()] = "RETIRED"
        state[(quiet_evt & cov).to_numpy()] = "TERMINATED"
        o["quiet_unverified"] = (quiet_src | quiet_evt) & ~cov
    else:
        o["quiet_unverified"] = quiet_src | quiet_evt
    o["state"] = state
    return o


def resolution_class(o: pd.DataFrame, tab: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Resolution class for live (non-EXPIRED) objects, and whether facility-level attribution is excluded.

    COMPLEX    within-object spread (spread_norm, in footprint widths) above X, the upper end of
               single-source positional noise: co-located sources merged into one object.
               "Thermal complex, facility-level attribution not claimed."
               Co-located sources cannot be found by measuring distance BETWEEN objects, because
               association merges them into one; the evidence survives only as spread WITHIN one.
    AMBIGUOUS  share of the object's detections whose best/second-best choice was within positional
               noise (see associate.ambiguous_flags) is at least `ambiguous_frac`.
    DISCRETE   neither.
    UNCALIBRATED  X or eps not yet measured (config null). Never silently DISCRETE.

    `attribution_excluded` is True for everything except DISCRETE. It is the exclusion rule for the
    retrospective facility-status validation: a documented closure at one plant must not be tested
    against an object that may cover several.
    """
    rc = cfg["resolution"]
    x, eps = rc.get("complex_spread_x"), rc.get("positional_noise_eps")
    live = o.index[o["state"] != "EXPIRED"]
    cls = pd.Series(pd.NA, index=o.index, dtype=object)
    if x is None or eps is None:
        cls[live] = "UNCALIBRATED"
    else:
        spread = tab["spread_norm"].reindex(live)
        amb = o.loc[live, "frac_ambiguous"]
        c = pd.Series("DISCRETE", index=live, dtype=object)
        c[(amb >= rc["ambiguous_frac"]).to_numpy()] = "AMBIGUOUS"
        c[(spread > x).to_numpy()] = "COMPLEX"
        cls[live] = c
    return pd.DataFrame({"resolution": cls, "attribution_excluded": cls.ne("DISCRETE") & cls.notna()})


def _nearest_other(lat: np.ndarray, lon: np.ndarray, max_m: float) -> np.ndarray:
    """Distance to the nearest other point, exact within max_m (inf beyond)."""
    n = len(lat)
    out = np.full(n, np.inf)
    if n < 2 or max_m <= 0:
        return out
    cos = np.cos(np.radians(np.abs(lat).max()))
    cx = np.floor(np.radians(lon) * 6371000.0 * cos / max_m).astype(np.int64)
    cy = np.floor(np.radians(lat) * 6371000.0 / max_m).astype(np.int64)
    cells: dict = {}
    for k, key in enumerate(zip(cx, cy)):
        cells.setdefault(key, []).append(k)
    for (x, y), idx in cells.items():
        idx = np.array(idx)
        nb = np.array([j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for j in cells.get((x + dx, y + dy), ())])
        d = _haversine(lat[idx][:, None], lon[idx][:, None], lat[nb][None, :], lon[nb][None, :])
        d[idx[:, None] == nb[None, :]] = np.inf
        out[idx] = d.min(axis=1)
    return out
