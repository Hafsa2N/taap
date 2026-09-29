"""Arm P: build the VIIRS pass schedule and the orbital-opportunity ledger, and validate them.

    python scripts/04b_pass_schedule.py      # after scripts/03 and scripts/04

Writes data/processed/observation_daily_armP.parquet, docs/phase4b_pass_schedule.md and
docs/figures/ledger_timeline_armP.png. Descriptives only: no CHANGED verdicts (Experiment A).
"""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.audit.checks import _md
from src.config import ROOT, load_config, resolve
from src.observe.ledger import build_ledger, opportunities
from src.observe.passes import build_passes
from src.observe.schedule import (VIIRS, arm_p_ledger, build_slots, finish_ledger, match_passes, occurrences_causal,
                                  out_of_service, slot_coverage, slot_table)

MODIS_WEIGHT = 0.3          # [PLAN] quality_weight_floor, prereg §2
OUTAGE = ("2026-04-28", "2026-06-02")


def main() -> int:
    cfg = load_config()
    oc = cfg["observation"]
    det = pd.read_parquet(resolve(cfg, "interim") / "detections.parquet").reset_index(drop=True)
    proc = ROOT / "data" / "processed"
    a = pd.read_parquet(proc / "assignments.parquet")
    objs = pd.read_parquet(proc / "objects.parquet").set_index("object_id")
    src = objs[objs["state"] == "SOURCE"].copy()
    src["first_date"] = pd.to_datetime(src["first_t"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata").dt.date
    end_date = det["ts_utc"].max().tz_convert("Asia/Kolkata").date()

    passes, pid = build_passes(det, oc["pass_gap_min"])
    slot = build_slots(passes)
    slots = slot_table(passes, slot)
    t0, t1 = int(det["ts_utc"].min().timestamp()), int(det["ts_utc"].max().timestamp())
    occ = occurrences_causal(passes, slot, t0, t1)            # Addendum 3: causal, drift-following phase
    matched = match_passes(occ, passes)
    oos = out_of_service(det)
    cover = slot_coverage(src, det, pid, slot, oc["expected_from_months"], oc["opportunity_radius_km"])
    med_opp = opportunities(src, det, pid, oc["opportunity_radius_km"])
    print(f"{len(slots)} slots; {len(occ):,} occurrences; {len(oos)} out-of-service satellite-days; "
          f"{len(cover):,} (object, slot) coverage pairs")

    viirs = arm_p_ledger(src, det, a, passes, pid, med_opp, cover, occ, matched, oos)
    sats = sorted(det["satellite"].unique())
    medium = build_ledger(src, passes, med_opp, a, pid, {s: 1 for s in sats}, end_date, sats)   # MODIS rows only used
    exp_modis = {"AQUA": 1, "TERRA": 1}                                                        # measured in scripts/04
    medium["n_unobserved"] = (medium["satellite"].map(exp_modis).fillna(0)
                              - (medium["n_detected"] + medium["n_no_detection"])).clip(lower=0).astype(int)
    led = finish_ledger(viirs, medium, MODIS_WEIGHT)
    led.to_parquet(proc / "observation_daily_armP.parquet", index=False)

    # --- 1. Schedule validity
    vp = passes[passes["satellite"].isin(VIIRS)].copy()
    vp["matched"] = vp.index.isin(set(matched.dropna().astype(int)))
    vp["month"] = pd.to_datetime(vp["date_ist"]).dt.strftime("%Y-%m")
    occ["has_pass"] = matched.notna().to_numpy()
    occ["month"] = pd.to_datetime(occ["date_ist"]).dt.strftime("%Y-%m")
    val = pd.DataFrame({
        "actual passes matched to a slot": vp.groupby("month")["matched"].mean(),
        "slot occurrences with an actual pass": occ.groupby("month")["has_pass"].mean(),
    }).round(3)
    unmatched = (1 - vp.groupby(["month", "satellite"])["matched"].mean().unstack()).round(3)
    per_sat = slots.groupby("satellite").agg(slots=("slot", "size"), passes=("n_passes", "sum"),
                                             median_passes_per_slot=("n_passes", "median"))

    # --- 2. Coverage by month: arm P vs MEDIUM, VIIRS only
    v = led[led["satellite"].isin(VIIRS)].copy()
    v["month"] = pd.to_datetime(v["obs_date"]).dt.strftime("%Y-%m")
    v["n_pass"] = v["n_detected"] + v["n_no_detection"]
    g = v.groupby(["month", "satellite"])[["n_pass", "n_unobserved"]].sum()
    cov_p = (g["n_pass"] / (g["n_pass"] + g["n_unobserved"])).unstack().round(3)
    medv = pd.read_parquet(proc / "observation_daily.parquet")
    medv = medv[medv["satellite"].isin(VIIRS)]
    medv["month"] = pd.to_datetime(medv["obs_date"]).dt.strftime("%Y-%m")
    gm = medv.groupby("month")[["n_detected", "n_no_detection", "n_unobserved"]].sum()
    cov_m = ((gm["n_detected"] + gm["n_no_detection"]) / gm.sum(axis=1)).round(3)

    # --- 3. What PASS_NO_DETECTION is made of, by month
    comp = v.groupby("month")[["n_detected", "n_nodet_active", "n_nodet_quiet", "n_unobserved"]].sum()
    comp["share_of_passes_QUIET"] = (comp["n_nodet_quiet"] / (comp["n_detected"] + comp["n_nodet_active"] + comp["n_nodet_quiet"])).round(3)
    comp = comp.rename(columns={"n_unobserved": "n_no_pass"})
    both = pd.DataFrame({"MEDIUM coverage (VIIRS)": cov_m, "arm P coverage (VIIRS)": (v.groupby("month")["n_pass"].sum()
                         / (v.groupby("month")["n_pass"].sum() + v.groupby("month")["n_unobserved"].sum())).round(3),
                         "share of arm-P passes REGIONAL_QUIET": comp["share_of_passes_QUIET"]})

    # --- 4. Figure: same object as the MEDIUM timeline
    oid = 1 if 1 in src.index else src["n_det"].idxmax()
    L = led[(led["object_id"] == oid) & (pd.to_datetime(led["obs_date"]) >= "2026-03-15")
            & (pd.to_datetime(led["obs_date"]) <= "2026-07-15")]
    fig, axes = plt.subplots(len(sats), 1, figsize=(12, 1.1 * len(sats) + 1.2), sharex=True)
    colors = [("n_detected", "#b8420f", "PASS_DETECTED", None), ("n_nodet_active", "#f2c9a0", "NO_DETECTION, region active", None),
              ("n_nodet_quiet", "#6b8fb5", "NO_DETECTION, region quiet (cloud or stand-down)", None),
              ("n_unobserved", "#9aa0a6", "NO_PASS / not observed", "///")]
    for ax, s in zip(axes, sats):
        r = L[L["satellite"] == s].set_index(pd.to_datetime(L.loc[L["satellite"] == s, "obs_date"])).sort_index()
        bottom = np.zeros(len(r))
        for col, c, lab, hatch in colors:
            ax.bar(r.index, r[col], bottom=bottom, width=1, color=c, label=lab, hatch=hatch, edgecolor="white", linewidth=0)
            bottom = bottom + r[col].to_numpy()
        ax.set_ylabel(s + ("\n(LOW tier)" if s not in VIIRS else ""), rotation=0, ha="right", va="center")
        ax.set_yticks([])
        ax.axvspan(pd.Timestamp(OUTAGE[0]), pd.Timestamp(OUTAGE[1]), color="k", alpha=0.06)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
    axes[0].legend(ncol=2, loc="lower left", bbox_to_anchor=(0, 1.02), frameon=False, fontsize=8)
    fig.suptitle(f"Arm P ledger (VIIRS pass schedule), SOURCE object {oid} - shaded: SNPP outage", fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(ROOT / "docs" / "figures" / "ledger_timeline_armP.png", dpi=130)

    snpp_out = v[(v["satellite"] == "SNPP") & (pd.to_datetime(v["obs_date"]) >= OUTAGE[0]) & (pd.to_datetime(v["obs_date"]) <= OUTAGE[1])]
    Lh = ["# Phase 4b — VIIRS pass schedule (arm P)", "",
          f"Run {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}. Rules: `prereg_phase4_opportunity.md` §2 and Addendum 2. "
          f"{len(src)} SOURCE objects; {len(led):,} daily rows. Descriptives only; no CHANGED verdicts.", "",
          "## 1. Is the schedule right?", "", "**[DATA]** Slots per satellite:", "", _md(per_sat), "",
          f"**[DATA]** Out-of-service satellite-days (Addendum 2 rule): {len(oos)} "
          f"({pd.Series([s for s, _ in oos]).value_counts().to_dict()}).", "",
          "**[DATA]** By month: share of actual VIIRS passes that match a slot occurrence (schedule validity; should stay "
          "high all year), and share of slot occurrences that left any detection in the AOI (activity; expected to "
          "fall in the monsoon):", "", _md(val), "",
          "**[DATA]** Share of actual VIIRS passes matching NO occurrence, by satellite and month (Addendum 3 reporting "
          "rule; slot phase is the causal trailing-90-day median):", "", _md(unmatched), "",
          "## 2. Coverage: arm P vs MEDIUM", "",
          "**[DATA]** VIIRS, all satellites pooled. Arm-P coverage should be flat except outages; MEDIUM tracks the season. "
          "The last column is the share of arm-P passes where nothing was detected anywhere within 150 km of the object "
          "(cloud OR regional stand-down):", "", _md(both), "",
          "**[DATA]** Arm P coverage by satellite and month:", "", _md(cov_p), "",
          f"**[DATA]** SNPP during the outage window: NO_PASS {int(snpp_out['n_unobserved'].sum()):,}, passes "
          f"{int(snpp_out['n_pass'].sum()):,} (edge days: IST vs UTC boundary).", "",
          "## 3. Composition of arm-P slots, VIIRS, by month", "", _md(comp), "",
          "## Figure", "", "`docs/figures/ledger_timeline_armP.png`: same object as the MEDIUM timeline, four states.", ""]
    (ROOT / "docs" / "phase4b_pass_schedule.md").write_text("\n".join(Lh) + "\n", encoding="utf-8")
    print(unmatched.to_string()); print(both.to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
