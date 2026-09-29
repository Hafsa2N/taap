"""Overpasses, reconstructed from detections.

A pass = consecutive detections of one satellite with no gap longer than `gap_min`. Measured on
the Odisha pull, a pass over the AOI lasts at most ~3 min, and passes of one satellite are hours
apart, so the split is unambiguous.

LIMITATION, measured (docs/phase4_ledger_note.md): a pass that detects nothing in the AOI does
not exist in this table. VIIRS passes-with-detections fall from ~2.7/day in the dry season to
~1/day in July, while the orbits do not change. Pass *existence* inferred this way is coupled to
detection activity.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def build_passes(det: pd.DataFrame, gap_min: float = 20) -> tuple[pd.DataFrame, pd.Series]:
    """Return (passes, pass_id per detection aligned to det.index)."""
    t = ((det["ts_utc"] - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)).to_numpy()
    sat = det["satellite"].to_numpy()
    order = np.lexsort((t, sat))
    ts, ss = t[order], sat[order]
    new = np.r_[True, (ss[1:] != ss[:-1]) | (np.diff(ts) > gap_min * 60)]
    pid_sorted = np.cumsum(new) - 1
    pid = np.empty(len(det), dtype=np.int64)
    pid[order] = pid_sorted
    pass_id = pd.Series(pid, index=det.index, name="pass_id")
    g = pd.DataFrame({"pass_id": pid, "satellite": sat, "t": t}).groupby("pass_id")
    passes = pd.DataFrame({"satellite": g["satellite"].first(), "t_start": g["t"].min(), "t_end": g["t"].max(),
                           "n_det": g.size()})
    passes["t_mid"] = (passes["t_start"] + passes["t_end"]) // 2
    passes["date_ist"] = (pd.to_datetime(passes["t_mid"], unit="s", utc=True)
                          .dt.tz_convert("Asia/Kolkata").dt.date)
    return passes, pass_id
