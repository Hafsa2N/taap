"""Link detections of the same place by DIFFERENT satellites within one overpass cluster.

All detections are retained. A second satellite detecting the same place is
independent confirmation that a thermal source was present — evidence, not a
duplicate to delete.

"Same overpass cluster", not "same instant": SNPP, NOAA-20 and NOAA-21 are phased
apart in their shared orbital plane. Measured on the Odisha pull, the median gap
between them for nearby detections is 22-50 min and even the 10th percentile is
above 15 min (docs/audit_note.md), so the window is 60 min. A 15-min window
linked 0.23% of detections.

What `n_confirming_sensors` does and does not mean: it counts satellites that
detected the place within the window. It does NOT account for whether a satellite
passed at all. Until the Phase-4 ledger supplies that, a low count can mean "no
second pass" as easily as "second pass saw nothing".

Spatial candidates come from a local metric grid whose cell size equals the
link radius, searched over the 3x3 neighbourhood. That guarantees every pair
within `radius_m` is examined (an H3 ring-1 disk only does so approximately).

WARNING — the timestamp bug this module is built to avoid:
    ts.astype("int64") on a tz-aware column returns the count in the column's
    *unit*. pandas 2.x columns can be datetime64[us] or [s], not only [ns]; the
    usual `// 10**9` then yields numbers ~1000x too small, every detection falls
    into the same time bucket and the time filter silently stops filtering.
    `_epoch_seconds` divides by a Timedelta instead, which is unit-independent.
    tests/test_corroborate.py pins this. Run pytest after ANY change here.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd

EARTH_R = 6371000.0
EPOCH = pd.Timestamp("1970-01-01", tz="UTC")


def _epoch_seconds(ts: pd.Series) -> np.ndarray:
    return ((ts - EPOCH) // pd.Timedelta(seconds=1)).to_numpy(dtype="int64")


def haversine_m(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp, dl = p2 - p1, np.radians(np.asarray(lon2) - np.asarray(lon1))
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * EARTH_R * np.arcsin(np.sqrt(a))


def _grid(lat: np.ndarray, lon: np.ndarray, cell_m: float) -> tuple[np.ndarray, np.ndarray]:
    # Scale longitude by cos of the most poleward latitude: projected x-distance is then
    # never larger than true distance, so a pair within cell_m is at most 1 cell apart.
    cos_min = np.cos(np.radians(np.nanmax(np.abs(lat))))
    y = np.radians(lat) * EARTH_R
    x = np.radians(lon) * EARTH_R * cos_min
    return np.floor(x / cell_m).astype(np.int64), np.floor(y / cell_m).astype(np.int64)


def candidate_pairs(df: pd.DataFrame, radius_m: float, window_s: float,
                    cross_satellite_only: bool = True) -> pd.DataFrame:
    """All pairs (i < j) within radius_m and window_s. Columns: i, j, dist_m, dt_s."""
    n = len(df)
    if n < 2:
        return pd.DataFrame(columns=["i", "j", "dist_m", "dt_s"])
    lat, lon = df["latitude"].to_numpy(float), df["longitude"].to_numpy(float)
    t = _epoch_seconds(df["ts_utc"])
    sat = df["satellite"].to_numpy()
    gx, gy = _grid(lat, lon, radius_m)
    tb = t // int(window_s)

    buckets: dict[tuple, list[int]] = defaultdict(list)
    for k, key in enumerate(zip(gx, gy, tb)):
        buckets[key].append(k)

    ii, jj = [], []
    for (x, y, b), idxs in buckets.items():
        a = np.array(idxs)
        cand = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dtb in (-1, 0, 1):          # dt=-1 needed: pairs straddle bucket edges
                    cand.extend(buckets.get((x + dx, y + dy, b + dtb), ()))
        c = np.array(cand)
        A, C = np.repeat(a, len(c)), np.tile(c, len(a))
        keep = A < C                             # each unordered pair once
        ii.append(A[keep]); jj.append(C[keep])
    i, j = np.concatenate(ii), np.concatenate(jj)
    if cross_satellite_only:
        m = sat[i] != sat[j]
        i, j = i[m], j[m]
    dt = np.abs(t[i] - t[j])
    dist = haversine_m(lat[i], lon[i], lat[j], lon[j])
    m = (dist <= radius_m) & (dt <= window_s)
    return pd.DataFrame({"i": i[m], "j": j[m], "dist_m": dist[m], "dt_s": dt[m]})


def corroborate(df: pd.DataFrame, radius_m: float = 500, window_s: float = 3600) -> pd.DataFrame:
    """Add corroboration_group_id and n_confirming_sensors. Keeps every row."""
    df = df.reset_index(drop=True).copy()
    pairs = candidate_pairs(df, radius_m, window_s)
    parent = np.arange(len(df))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in zip(pairs["i"].to_numpy(), pairs["j"].to_numpy()):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)   # union-find: 3-way sighting = one group

    df["corroboration_group_id"] = [find(k) for k in range(len(df))]
    n_sat = df.groupby("corroboration_group_id")["satellite"].nunique()
    df["n_confirming_sensors"] = df["corroboration_group_id"].map(n_sat).astype(int)
    return df


def corroboration_sweep(df: pd.DataFrame, radius_m: float, windows_min: list[int]) -> pd.DataFrame:
    """Share of detections with a cross-satellite (and, for reference, same-satellite) neighbour
    within radius_m, for each window. Pairs are computed once at the widest window."""
    df = df.reset_index(drop=True)
    p = candidate_pairs(df, radius_m, max(windows_min) * 60, cross_satellite_only=False)
    sat = df["satellite"].to_numpy()
    same = sat[p["i"].to_numpy()] == sat[p["j"].to_numpy()]
    rows = []
    for w in windows_min:
        m = (p["dt_s"] <= w * 60).to_numpy()
        out = {}
        for name, sel in (("cross_satellite", m & ~same), ("same_satellite", m & same)):
            hit = np.zeros(len(df), bool)
            hit[p["i"].to_numpy()[sel]] = True
            hit[p["j"].to_numpy()[sel]] = True
            out[name] = hit.mean()
        rows.append({"window_min": w, **out})
    return pd.DataFrame(rows)
