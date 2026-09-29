"""Regional context at H3 r5. r5 INFORMS, it never OWNS: object identity stays at r8.

A dispersed flare field is N objects that know they belong to one region, not one object at a
coarser scale. Everything here is computed AS OF T from detections at or before T.

    n_active_siblings_r5     other objects in the same r5 parent with a detection in the last `active_days`
    regional_persistence_r5  share of the last `persistence_days` days with any detection in the region
    dispersion_index_r5      normalised Shannon entropy of the region's detections across r8 cells
                             (0 = all in one cell, 1 = evenly spread), same window
    is_dispersed_member      n_active_siblings_r5 >= min_siblings AND dispersion >= min_dispersion
"""
from __future__ import annotations

import h3
import numpy as np
import pandas as pd

DAY = 86400


def regional(h: pd.DataFrame, o: pd.DataFrame, T: pd.Timestamp, cfg: dict) -> pd.DataFrame:
    rc = cfg["regional"]
    tT = int((T - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1))
    r8 = pd.Series([h3.latlng_to_cell(a, b, 8) for a, b in zip(o["lat"], o["lon"])], index=o.index)
    r5 = r8.map(lambda c: h3.cell_to_parent(c, 5))

    win = h[(h["t"] <= tT) & (h["t"] > tT - rc["persistence_days"] * DAY)].copy()
    win["r8"] = win["object_id"].map(r8)
    win["r5"] = win["object_id"].map(r5)

    active = o.index[(tT - o["last_t"]) <= rc["active_days"] * DAY]
    n_active_r5 = r5[active].value_counts()
    self_active = pd.Series(o.index.isin(active).astype(int), index=o.index)
    siblings = r5.map(n_active_r5).fillna(0).astype(int) - self_active

    days = win.groupby("r5")["day"].nunique() / rc["persistence_days"]

    def entropy(s: pd.Series) -> float:
        c = s.value_counts().to_numpy(float)
        if len(c) <= 1:
            return 0.0
        p = c / c.sum()
        return float(-(p * np.log(p)).sum() / np.log(len(c)))
    disp = win.groupby("r5")["r8"].apply(entropy)

    out = pd.DataFrame({"h3_r8": r8, "h3_r5": r5, "n_active_siblings_r5": siblings,
                        "regional_persistence_r5": r5.map(days).fillna(0.0),
                        "dispersion_index_r5": r5.map(disp).fillna(0.0)})
    out["is_dispersed_member"] = ((out["n_active_siblings_r5"] >= rc["min_siblings"])
                                  & (out["dispersion_index_r5"] >= rc["min_dispersion"]))
    return out
