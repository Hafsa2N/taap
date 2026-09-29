"""The observation ledger: for each SOURCE object, what each satellite could and did see, per day.

Three states per (object, pass):
    DETECTED                 the object has a detection in that pass
    OBSERVED_NO_DETECTION    the satellite could have seen the object in that pass, reported nothing there
    NOT_OBSERVED             no pass we can establish (the count of expected slots not accounted for)

Deliberately NOT said: "below threshold" (a pass with no detection could be a weak source, a miss or
an algorithm quirk) and "cloud" (no cloud data).

Opportunity tier implemented here: MEDIUM (empirical). Satellite S could see location L during pass p
if p has any detection within `opportunity_radius_km` of L. KNOWN COUPLING: this ties "could see" to
detection activity near L (see passes.py and docs/phase4_ledger_note.md).

Expected slots per satellite per day are MEASURED, not assumed: the dry-season mean number of
observed passes per day per object, rounded (config `observation.expected_slots`, filled by
scripts/04_ledger.py). NOT_OBSERVED = max(0, expected - observed).

Rules that keep the table bounded:
  * SOURCE objects only (a transient fire has no baseline);
  * daily totals, not every pass;
  * rows run from the object's FIRST detection (first_seen), not from its promotion date: a source
    promoted from EVENT must not start life with no history.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.objects.associate import _haversine

LEDGER_COLUMNS = ["object_id", "obs_date", "satellite", "n_detected", "n_no_detection", "n_unobserved",
                  "w_detected", "w_no_detection"]


def opportunities(obj: pd.DataFrame, det: pd.DataFrame, pass_id: pd.Series, radius_km: float,
                  round_deg: float = 0.01) -> pd.DataFrame:
    """(object_id, pass_id) pairs where the pass had a detection within radius_km of the object."""
    pts = pd.DataFrame({"pass_id": pass_id.to_numpy(),
                        "lat": (det["latitude"] / round_deg).round().to_numpy() * round_deg,
                        "lon": (det["longitude"] / round_deg).round().to_numpy() * round_deg}).drop_duplicates()
    olat, olon, oid = obj["lat"].to_numpy(), obj["lon"].to_numpy(), obj.index.to_numpy()
    r = radius_km * 1000.0
    out = []
    for p, g in pts.groupby("pass_id", sort=False):
        # coarse box prefilter, then exact distance
        dlat = r / 111_320.0
        box = (np.abs(olat[:, None] - g["lat"].to_numpy()[None, :]) <= dlat).any(axis=1)
        if not box.any():
            continue
        idx = np.flatnonzero(box)
        d = _haversine(olat[idx][:, None], olon[idx][:, None], g["lat"].to_numpy()[None, :], g["lon"].to_numpy()[None, :])
        hit = idx[(d <= r).any(axis=1)]
        out.append(pd.DataFrame({"object_id": oid[hit], "pass_id": p}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["object_id", "pass_id"])


def build_ledger(source: pd.DataFrame, passes: pd.DataFrame, opp: pd.DataFrame, assign: pd.DataFrame,
                 pass_id: pd.Series, expected_slots: dict, end_date, satellites=None) -> pd.DataFrame:
    """Daily ledger for SOURCE objects.

    source: index object_id, column first_date (IST date of first detection).
    opp: (object_id, pass_id) opportunity pairs.  assign/pass_id: aligned per detection.
    """
    satellites = satellites or sorted(expected_slots)
    src_ids = set(source.index)
    # passes in which each SOURCE object was itself detected (a detection proves the opportunity)
    own = pd.DataFrame({"object_id": assign["object_id"].to_numpy(), "pass_id": pass_id.to_numpy()})
    own = own[own["object_id"].isin(src_ids)].drop_duplicates()
    own["detected"] = True
    obs = pd.concat([opp[opp["object_id"].isin(src_ids)], own[["object_id", "pass_id"]]]).drop_duplicates()
    obs = obs.merge(own, on=["object_id", "pass_id"], how="left")
    obs["detected"] = obs["detected"].fillna(False).astype(bool)
    obs = obs.join(passes[["satellite", "date_ist"]], on="pass_id")
    daily = obs.groupby(["object_id", "date_ist", "satellite"]).agg(
        n_detected=("detected", "sum"), n_observed=("detected", "size")).reset_index()
    daily["n_no_detection"] = daily["n_observed"] - daily["n_detected"]

    # full calendar from first_seen to end, so NOT_OBSERVED days exist as rows
    frames = []
    for oid, first in source["first_date"].items():
        days = pd.date_range(first, end_date, freq="D").date
        frames.append(pd.DataFrame({"object_id": oid, "date_ist": np.repeat(days, len(satellites)),
                                    "satellite": np.tile(satellites, len(days))}))
    cal = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=["object_id", "date_ist", "satellite"])
    led = cal.merge(daily, on=["object_id", "date_ist", "satellite"], how="left")
    for c in ("n_detected", "n_no_detection", "n_observed"):
        led[c] = led[c].fillna(0).astype(int)
    exp = led["satellite"].map(expected_slots).astype(int)
    led["n_unobserved"] = (exp - led["n_observed"]).clip(lower=0)
    led["w_detected"] = led["n_detected"].astype(float)          # MEDIUM tier weight 1.0
    led["w_no_detection"] = led["n_no_detection"].astype(float)
    led = led.rename(columns={"date_ist": "obs_date"})
    return led[LEDGER_COLUMNS].astype({"n_detected": "int16", "n_no_detection": "int16", "n_unobserved": "int16"})
