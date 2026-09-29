"""VIIRS pass schedule: orbital opportunity, independent of detection activity.

Rules are fixed in docs/prereg_phase4_opportunity.md §2 and Addendum 2.

The JPSS satellites (SNPP, NOAA-20, NOAA-21) repeat their ground track every 16 days: 89% of
NOAA-20/21 passes over the AOI recur one cycle later within 2 min (84% SNPP). So pass times
observed in the dry season, folded onto the 16-day cycle, give a schedule of *slots* that
predicts when a satellite passes, whether or not anything burns.

Per (object, slot occurrence) the arm-P ledger records one of:
    NO_PASS                  satellite out of service that day (Addendum 2 rule)
    PASS_DETECTED            the object was detected in the matching actual pass
    PASS_NO_DETECTION        orbital opportunity, nothing at the object, qualified as
      ACTIVE                 the actual pass detected something within 150 km (likely a real quiet source)
      QUIET                  no detection within 150 km, or no actual pass at all
                             (cloud OR regional stand-down; we cannot tell which)
Says nothing about cloud: no cloud data.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.observe.ledger import opportunities

CYCLE_S = 16 * 86400
EPOCH = 1_704_067_200          # 2024-01-01T00:00Z; any fixed epoch works
VIIRS = ("SNPP", "NOAA20", "NOAA21")
IST = "Asia/Kolkata"


def phase(t) -> np.ndarray:
    return (np.asarray(t, dtype=np.int64) - EPOCH) % CYCLE_S


def build_slots(passes: pd.DataFrame, tol_s: int = 300, sats=VIIRS) -> pd.Series:
    """Slot id per pass (VIIRS only; others NaN). Phases within tol_s of a neighbour share a slot."""
    slot = pd.Series(np.nan, index=passes.index)
    next_id = 0
    for s in sats:
        p = passes[passes["satellite"] == s]
        if p.empty:
            continue
        ph = phase(p["t_mid"].to_numpy())
        order = np.argsort(ph)
        sp = ph[order]
        new = np.r_[True, np.diff(sp) > tol_s]
        ids = np.cumsum(new) - 1
        if len(sp) > 1 and (sp[0] + CYCLE_S - sp[-1]) <= tol_s:     # wrap-around: first and last cluster are one
            ids[ids == ids[-1]] = 0
        _, ids = np.unique(ids, return_inverse=True)
        out = np.empty(len(p), dtype=np.int64)
        out[order] = ids + next_id
        slot.loc[p.index] = out
        next_id += ids.max() + 1
    return slot


def slot_table(passes: pd.DataFrame, slot: pd.Series) -> pd.DataFrame:
    p = passes.assign(slot=slot).dropna(subset=["slot"])
    p["phase"] = phase(p["t_mid"].to_numpy())

    def circ_median(x):
        x = np.sort(x.to_numpy())
        if x[-1] - x[0] > CYCLE_S / 2:                                 # cluster straddles the wrap
            x = np.where(x < CYCLE_S / 2, x + CYCLE_S, x)
        return int(np.median(x)) % CYCLE_S
    g = p.groupby("slot")
    return pd.DataFrame({"satellite": g["satellite"].first(), "phase": g["phase"].apply(circ_median),
                         "n_passes": g.size()}).rename_axis("slot").reset_index().astype({"slot": int})


def occurrences(slots: pd.DataFrame, t_start: int, t_end: int) -> pd.DataFrame:
    k0 = (t_start - EPOCH) // CYCLE_S - 1
    k1 = (t_end - EPOCH) // CYCLE_S + 1
    ks = np.arange(k0, k1 + 1)
    occ = pd.DataFrame({"slot": np.repeat(slots["slot"].to_numpy(), len(ks)),
                        "satellite": np.repeat(slots["satellite"].to_numpy(), len(ks)),
                        "t": EPOCH + np.tile(ks, len(slots)) * CYCLE_S + np.repeat(slots["phase"].to_numpy(), len(ks))})
    occ = occ[(occ["t"] >= t_start) & (occ["t"] <= t_end)].reset_index(drop=True)
    occ["date_ist"] = pd.to_datetime(occ["t"], unit="s", utc=True).dt.tz_convert(IST).dt.date
    return occ


def match_passes(occ: pd.DataFrame, passes: pd.DataFrame, tol_s: int = 600) -> pd.Series:
    """Actual pass_id matching each occurrence (same satellite, |dt| <= tol_s), else NaN."""
    out = pd.Series(np.nan, index=occ.index)
    for s, o in occ.groupby("satellite"):
        p = passes[passes["satellite"] == s].sort_values("t_mid")
        if p.empty:
            continue
        pt, pid = p["t_mid"].to_numpy(), p.index.to_numpy()
        i = np.clip(np.searchsorted(pt, o["t"].to_numpy()), 1, len(pt) - 1) if len(pt) > 1 else np.zeros(len(o), int)
        left, right = pt[np.maximum(i - 1, 0)], pt[i]
        use_right = np.abs(right - o["t"].to_numpy()) < np.abs(left - o["t"].to_numpy())
        j = np.where(use_right, i, np.maximum(i - 1, 0))
        ok = np.abs(pt[j] - o["t"].to_numpy()) <= tol_s
        out.loc[o.index[ok]] = pid[j[ok]]
    return out


def out_of_service(det: pd.DataFrame, min_others: int = 50, sats=VIIRS) -> set[tuple[str, object]]:
    """(satellite, IST date) pairs: zero AOI detections while the other VIIRS satellites had >= min_others."""
    c = pd.crosstab(det["date_ist"], det["satellite"])
    days = pd.date_range(min(c.index), max(c.index), freq="D").date
    sats = [x for x in sats if x in c.columns]                       # only satellites present in the data
    c = c.reindex(days, fill_value=0)[sats]
    out = set()
    for s in sats:
        others = c[[x for x in sats if x != s]].sum(axis=1)
        for d in c.index[(c[s] == 0) & (others >= min_others)]:
            out.add((s, d))
    return out


def slot_coverage(obj: pd.DataFrame, det: pd.DataFrame, pass_id: pd.Series, slot_of_pass: pd.Series,
                  months, radius_km: float) -> pd.DataFrame:
    """(object_id, slot) pairs: dry-season detections of that slot, pooled over cycles, within radius."""
    mm = pd.to_datetime(det["date_ist"]).dt.strftime("%m")
    s = pass_id.map(slot_of_pass)
    keep = mm.isin(months).to_numpy() & s.notna().to_numpy()
    pseudo = s[keep].astype(int).rename("pass_id")          # treat each slot as one pooled "pass"
    pairs = opportunities(obj, det.loc[keep], pseudo, radius_km)
    return pairs.rename(columns={"pass_id": "slot"})


def arm_p_ledger(src: pd.DataFrame, det: pd.DataFrame, assign: pd.DataFrame, passes: pd.DataFrame,
                 pass_id: pd.Series, medium_opp: pd.DataFrame, cover: pd.DataFrame, occ: pd.DataFrame,
                 matched: pd.Series, oos: set) -> pd.DataFrame:
    """VIIRS part of the arm-P daily ledger for SOURCE objects (see module docstring for states)."""
    occ = occ.assign(pass_id=matched)
    x = cover.merge(occ, on="slot")                                         # object x covering occurrence
    x = x[x["object_id"].isin(src.index)]
    first = src["first_date"]
    x = x[pd.to_datetime(x["date_ist"]) >= pd.to_datetime(x["object_id"].map(first))]

    own = pd.DataFrame({"object_id": assign["object_id"].to_numpy(), "pass_id": pass_id.to_numpy()}).drop_duplicates()
    own = own[own["object_id"].isin(src.index)]
    own_set = set(zip(own["object_id"], own["pass_id"]))
    act_set = set(zip(medium_opp["object_id"], medium_opp["pass_id"]))

    is_oos = np.array([(s, d) in oos for s, d in zip(x["satellite"], x["date_ist"])])
    has_pass = x["pass_id"].notna().to_numpy()
    pid = x["pass_id"].fillna(-1).astype(np.int64).to_numpy()
    detected = np.array([(o, p) in own_set for o, p in zip(x["object_id"], pid)]) & has_pass
    active = np.array([(o, p) in act_set for o, p in zip(x["object_id"], pid)]) & has_pass
    state = np.select([is_oos, detected, active], ["NO_PASS", "PASS_DETECTED", "PASS_NO_DETECTION_ACTIVE"],
                      "PASS_NO_DETECTION_QUIET")
    x = x.assign(state=state)

    # Detections in VIIRS passes that match no covering occurrence still prove a pass (Addendum 2).
    used = set(zip(x.loc[x["state"] == "PASS_DETECTED", "object_id"], pid[x["state"].to_numpy() == "PASS_DETECTED"]))
    vp = passes[passes["satellite"].isin(VIIRS)]
    extra = own[own["pass_id"].isin(vp.index)]
    extra = extra[[(o, p) not in used for o, p in zip(extra["object_id"], extra["pass_id"])]]
    extra = extra.join(vp[["satellite", "date_ist"]], on="pass_id").assign(state="PASS_DETECTED")

    rows = pd.concat([x[["object_id", "date_ist", "satellite", "state"]],
                      extra[["object_id", "date_ist", "satellite", "state"]]], ignore_index=True)
    t = pd.crosstab([rows["object_id"], rows["date_ist"], rows["satellite"]], rows["state"])
    for c in ("NO_PASS", "PASS_DETECTED", "PASS_NO_DETECTION_ACTIVE", "PASS_NO_DETECTION_QUIET"):
        if c not in t:
            t[c] = 0
    t = t.reset_index().rename(columns={"date_ist": "obs_date", "PASS_DETECTED": "n_detected",
                                        "PASS_NO_DETECTION_ACTIVE": "n_nodet_active",
                                        "PASS_NO_DETECTION_QUIET": "n_nodet_quiet", "NO_PASS": "n_no_pass"})
    return t[["object_id", "obs_date", "satellite", "n_detected", "n_nodet_active", "n_nodet_quiet", "n_no_pass"]]


def finish_ledger(viirs: pd.DataFrame, medium: pd.DataFrame, modis_weight: float) -> pd.DataFrame:
    """Combine VIIRS arm-P rows with MODIS LOW-tier rows (MEDIUM-tier opportunity, down-weighted).

    Output keeps the posterior's column contract: w_detected, w_no_detection, n_detected,
    n_no_detection, n_unobserved (= NO_PASS for VIIRS; MEDIUM-tier unobserved for MODIS).
    """
    v = viirs.copy()
    v["n_no_detection"] = v["n_nodet_active"] + v["n_nodet_quiet"]
    v["n_unobserved"] = v["n_no_pass"]
    v["w_detected"] = v["n_detected"].astype(float)
    v["w_no_detection"] = v["n_no_detection"].astype(float)          # arm P counts EVERY pass-no-detection
    m = medium[~medium["satellite"].isin(VIIRS)].copy()
    m["n_nodet_active"], m["n_nodet_quiet"], m["n_no_pass"] = m["n_no_detection"], 0, m["n_unobserved"]
    m["w_detected"] = modis_weight * m["n_detected"]
    m["w_no_detection"] = modis_weight * m["n_no_detection"]
    cols = ["object_id", "obs_date", "satellite", "n_detected", "n_no_detection", "n_nodet_active", "n_nodet_quiet",
            "n_unobserved", "w_detected", "w_no_detection"]
    out = pd.concat([v[cols], m[cols]], ignore_index=True)
    num = cols[3:]
    out[num] = out[num].apply(pd.to_numeric)
    return out


def occurrences_causal(passes: pd.DataFrame, slot: pd.Series, t_start: int, t_end: int,
                       window_days: int = 90) -> pd.DataFrame:
    """Slot occurrences whose phase follows orbit drift, estimated only from the past (Addendum 3).

    An occurrence at time t uses the median phase of the slot's member passes in [t - window, t).
    Before a slot has that much history, its first `window_days` of member passes are used
    (start-up exception, disclosed). Phases are unwrapped around the slot's median so a slot that
    straddles the cycle boundary is handled.
    """
    p = passes.assign(slot=slot).dropna(subset=["slot"])
    p["slot"] = p["slot"].astype(int)
    rows = []
    W = window_days * 86400
    for s_id, g in p.groupby("slot"):
        g = g.sort_values("t_mid")
        t = g["t_mid"].to_numpy()
        ph = phase(t)
        ref = np.median(ph)
        rel = ((ph - ref + CYCLE_S // 2) % CYCLE_S) - CYCLE_S // 2        # unwrap around the slot median
        start_up = rel[t < t[0] + W]
        k0 = (t_start - EPOCH) // CYCLE_S - 1
        k1 = (t_end - EPOCH) // CYCLE_S + 1
        for k in range(k0, k1 + 1):
            nominal = EPOCH + k * CYCLE_S + ref
            past = rel[(t >= nominal - W) & (t < nominal)]
            est = np.median(past) if len(past) else np.median(start_up)
            tk = int(round(nominal + est))
            if t_start <= tk <= t_end:
                rows.append((s_id, g["satellite"].iloc[0], tk))
    occ = pd.DataFrame(rows, columns=["slot", "satellite", "t"])
    occ["date_ist"] = pd.to_datetime(occ["t"], unit="s", utc=True).dt.tz_convert(IST).dt.date
    return occ
