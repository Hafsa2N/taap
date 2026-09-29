"""Experiment A. Protocol: docs/protocol_exp_a.md (locked) + Addendum 1.

    python scripts/06_experiment_a.py

Writes docs/experiments/exp_a.md and data/processed/exp_a_rows.parquet.
"""
import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from src.audit.checks import _md
from src.config import ROOT, load_config, resolve
from src.eval.exp_a import (BASE, CUR, MIN_BASE, SEASON, cube, drop_satellite, inject_coverage_loss,
                            inject_real_drop, stratum, verdict)

ARMS = ["P", "M", "C"]
ARM_LABEL = {"P": "P — pass schedule (primary)", "M": "M — activity-based (CIRCULAR)", "C": "C — count control"}
PRIMARY_END, CHECK_END = "2026-06-02", "2025-06-02"
INJ_SAT = "NOAA20"


def cluster_boot(df: pd.DataFrame, col: str, reps=2000, seed=0):
    """Rate of boolean `col` with a 95% CI from resampling OBJECTS (rows of one object stay together)."""
    if df.empty:
        return np.nan, np.nan, np.nan, 0
    g = df.groupby("object_id")[col].agg(["sum", "size"])
    s, n = g["sum"].to_numpy(float), g["size"].to_numpy(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(g), size=(reps, len(g)))
    b = s[idx].sum(1) / n[idx].sum(1)
    return s.sum() / n.sum(), float(np.quantile(b, .025)), float(np.quantile(b, .975)), int(n.sum())


def fmt(r):
    rate, lo, hi, n = r
    return f"{rate:.3f} [{lo:.3f}, {hi:.3f}] (n={n})" if n else "n/a"


def main() -> int:
    cfg = load_config()
    det = pd.read_parquet(resolve(cfg, "interim") / "detections.parquet").reset_index(drop=True)
    proc = ROOT / "data" / "processed"
    a = pd.read_parquet(proc / "assignments.parquet")
    objs = pd.read_parquet(proc / "objects.parquet").set_index("object_id")
    src = objs[objs["state"] == "SOURCE"]
    first = pd.to_datetime(src["first_t"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata").dt.date
    sats = sorted(det["satellite"].unique())
    obj_ids = list(src.index)
    days = list(pd.date_range(det["date_ist"].min(), det["date_ist"].max(), freq="D").date)
    dix = {d: i for i, d in enumerate(days)}

    P = pd.read_parquet(proc / "observation_daily_armP.parquet")
    M = pd.read_parquet(proc / "observation_daily.parquet")
    C = (pd.DataFrame({"object_id": a["object_id"], "satellite": det["satellite"], "obs_date": det["date_ist"]})
         .groupby(["object_id", "satellite", "obs_date"]).size().rename("n").reset_index())
    arms = {
        "P": {**cube(P, {"ndet": "n_detected", "nnod": "n_no_detection", "nun": "n_unobserved", "nquiet": "n_nodet_quiet"},
                     sats, obj_ids, days), "w": np.array([0.3 if s in ("AQUA", "TERRA") else 1.0 for s in sats])},
        "M": {**cube(M, {"ndet": "n_detected", "nnod": "n_no_detection", "nun": "n_unobserved"}, sats, obj_ids, days),
              "w": np.ones(len(sats))},
        "C": cube(C, {"cnt": "n"}, sats, obj_ids, days),
    }
    s_snpp, s_inj = sats.index("SNPP"), sats.index(INJ_SAT)
    first_ix = np.array([dix.get(d, 0) for d in first])

    def eligible(e):
        return first_ix <= e - CUR - BASE + 1

    def base_count(e):
        return arms["C"]["cnt"][:, :, e - CUR - BASE + 1:e - CUR + 1].sum((0, 2))

    rows = []

    def record(test, e, arm_name, v, extra=None):
        el = eligible(e)
        d = v.assign(object_id=obj_ids, test=test, end=days[e], arm=arm_name, eligible=el,
                     base_count=base_count(e), season=SEASON[days[e].month], **(extra or {}))
        rows.append(d[el])

    # ---------------- §3 primary: SNPP outage counterfactual, and the 2025 same-season check
    prim = []
    for label, end in (("SNPP outage (2026)", PRIMARY_END), ("same-season check (2025)", CHECK_END)):
        e = dix[pd.Timestamp(end).date()]
        el = eligible(e)
        for name in ARMS:
            act = verdict(name, arms[name], e)
            ref = verdict(name, drop_satellite(name, arms[name], s_snpp), e)
            fa = (act["verdict"] == "CHANGED") & (ref["verdict"] != "CHANGED")
            rev = (act["verdict"] != "CHANGED") & (ref["verdict"] == "CHANGED")
            d = pd.DataFrame({"object_id": obj_ids, "fa": fa, "rev": rev})[el]
            r = cluster_boot(d, "fa")
            prim.append({"window": label, "arm": ARM_LABEL[name], "eligible": int(el.sum()),
                         "CHANGED actual": int((act["verdict"] == "CHANGED")[el].sum()),
                         "CHANGED without SNPP": int((ref["verdict"] == "CHANGED")[el].sum()),
                         "UNCERTAIN actual": int((act["verdict"] == "UNCERTAIN")[el].sum()),
                         "outage-attributable false alarm rate [95% CI]": fmt(r),
                         "reverse flips": int(d["rev"].sum()),
                         "P: mean REGIONAL_QUIET share of those alarms": (float(act.loc[fa & el, "quiet_share"].mean())
                                                                          if "quiet_share" in act and (fa & el).any() else np.nan)})
            record(label, e, name, act.assign(ref_verdict=ref["verdict"].to_numpy()))
    prim = pd.DataFrame(prim)

    # ---------------- Addendum 1: injections at 4 random end dates per season (seed 0)
    rng = np.random.default_rng(0)
    cand = np.arange(CUR + BASE - 1, len(days))
    ends = {}
    for season in ("dry", "transition", "monsoon"):
        pool = [i for i in cand if SEASON[days[i].month] == season]
        ends[season] = sorted(rng.choice(pool, size=4, replace=False).tolist())

    inj = []
    for season, es in ends.items():
        for e in es:
            for name in ARMS:
                base = verdict(name, arms[name], e)
                record("no injection", e, name, base)
                variants = {
                    "I1 (14 d)": inject_coverage_loss(name, arms[name], s_inj, e - 13, e),
                    "I1-30": inject_coverage_loss(name, arms[name], s_inj, e - CUR + 1, e),
                    "I2 (14 d)": inject_real_drop(name, arms[name], e - 13, e),
                    "I2-30": inject_real_drop(name, arms[name], e - CUR + 1, e),
                }
                cov_p = None
                for vname, arm_i in variants.items():
                    v = verdict(name, arm_i, e)
                    if name == "P":
                        cov_p = v["coverage"].to_numpy()
                    covp = verdict("P", inject_coverage_loss("P", arms["P"], s_inj, e - (13 if "14" in vname else CUR - 1), e), e)["coverage"].to_numpy() \
                        if vname.startswith("I1") else verdict("P", arms["P"], e)["coverage"].to_numpy()
                    d = pd.DataFrame({"object_id": obj_ids, "base": base["verdict"].to_numpy(), "inj": v["verdict"].to_numpy(),
                                      "base_count": base_count(e), "stratum": stratum(covp)})[eligible(e)]
                    d["season"], d["arm"], d["injection"], d["end"] = season, name, vname, days[e]
                    inj.append(d)
    inj = pd.concat(inj, ignore_index=True)
    inj["false_alarm"] = (inj["inj"] == "CHANGED") & (inj["base"] != "CHANGED")
    inj["detected"] = inj["inj"] == "CHANGED"

    def table_i1(by):
        out = []
        for keys, g in inj[inj["injection"].str.startswith("I1")].groupby(by):
            out.append({**dict(zip(by, keys)), "false alarm rate [95% CI]": fmt(cluster_boot(g, "false_alarm"))})
        return pd.DataFrame(out)

    def table_i2(by):
        out = []
        g0 = inj[inj["injection"].str.startswith("I2") & (inj["base"] != "CHANGED") & (inj["base_count"] >= MIN_BASE)]
        for keys, g in g0.groupby(by):
            out.append({**dict(zip(by, keys)), "power: CHANGED rate [95% CI]": fmt(cluster_boot(g, "detected"))})
        return pd.DataFrame(out)

    i1 = table_i1(["injection", "season", "arm"]).pivot(index=["injection", "season"], columns="arm")
    i1.columns = [c[1] for c in i1.columns]
    i1s = table_i1(["injection", "stratum", "arm"]).pivot(index=["injection", "stratum"], columns="arm")
    i1s.columns = [c[1] for c in i1s.columns]
    i2 = table_i2(["injection", "season", "arm"]).pivot(index=["injection", "season"], columns="arm")
    i2.columns = [c[1] for c in i2.columns]

    allrows = pd.concat(rows, ignore_index=True)
    ni = allrows[allrows["test"] == "no injection"].copy()
    ni["changed"] = ni["verdict"] == "CHANGED"
    ni["uncertain"] = ni["verdict"] == "UNCERTAIN"
    rates = []
    for (season, arm), g in ni.groupby(["season", "arm"]):
        r = {"season": season, "arm": arm, "CHANGED rate [95% CI]": fmt(cluster_boot(g, "changed")),
             "UNCERTAIN rate": round(g["uncertain"].mean(), 3)}
        if arm == "P":
            r["P: mean REGIONAL_QUIET share of CHANGED"] = round(g.loc[g["changed"], "quiet_share"].mean(), 3) if g["changed"].any() else np.nan
        rates.append(r)
    rates = pd.DataFrame(rates)
    allrows.drop(columns=[c for c in allrows.columns if allrows[c].dtype == object and c not in
                          ("verdict", "test", "arm", "season", "ref_verdict")], errors="ignore")
    allrows.astype({"end": str}).to_parquet(proc / "exp_a_rows.parquet", index=False)
    inj.astype({"end": str}).to_parquet(proc / "exp_a_injections.parquet", index=False)

    ph = (ROOT / "docs" / "protocol_exp_a.sha256").read_text().split()[0]
    L = ["# Experiment A — results", "",
         f"Run {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC} under `protocol_exp_a.md` (locked; fixed-part SHA-256 "
         f"`{ph[:16]}…`) and its Addendum 1. {len(obj_ids)} SOURCE objects; eligibility = first detection on or before the "
         "baseline start. Current window 30 d, baseline 90 d before it. CHANGED = activity at least halved with 95% posterior "
         "probability (P, M) or count at least halved (C).", "",
         "Epistemic labels: every number here is **[EXPERIMENTAL RESULT]** on this pull. Injection rows are **SYNTHETIC** "
         "manipulations of real data; the SNPP outage is **REAL**.", "",
         "## 1. Primary: the SNPP outage (real, no injection)", "",
         "Counterfactual: each arm's verdict with the data as observed, against the same arm with SNPP removed from both "
         "windows. An alarm that disappears without SNPP was caused by the coverage loss alone. The 2025 row is the same "
         "comparison when SNPP was working: it should be ~0 for every arm.", "", _md(prim), "",
         "## 2. Supplement: injections (SYNTHETIC)", "",
         f"End dates (seed 0): {', '.join(f'{k}: ' + ', '.join(str(days[i]) for i in v) for k, v in ends.items())}. "
         f"I1 removes {INJ_SAT}.", "",
         "### I1 — coverage loss. Correct response: no CHANGED. False alarm = CHANGED with injection, not without.", "",
         "By season:", "", _md(i1), "", "By arm-P coverage stratum under the injection:", "", _md(i1s), "",
         "### I2 — real drop (object's own detections deleted). Correct response: CHANGED.", "",
         "Power among objects not CHANGED without the injection and with >= 5 baseline detections. I2 (14 d) is "
         "expected near-zero by construction (Addendum 1); I2-30 is the power test.", "", _md(i2), "",
         "## 3. CHANGED rates without injection (no ground truth: rates, not false-alarm rates)", "", _md(rates), ""]
    out = ROOT / "docs" / "experiments" / "exp_a.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(prim.to_string()); print(i1.to_string()); print(i1s.to_string()); print(i2.to_string()); print(rates.to_string())
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
