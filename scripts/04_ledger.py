"""Phase 4: build the observation ledger for SOURCE objects, diagnose it, and plot a timeline.

    python scripts/04_ledger.py      # needs scripts/03_association_sweep.py outputs

Writes data/processed/observation_daily.parquet, docs/phase4_ledger_note.md and
docs/figures/ledger_timeline.png.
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
from src.observe.posterior import posterior

OUTAGE = ("2026-04-28", "2026-06-02")
CONTROL = ("2025-04-28", "2025-06-02")          # same calendar window, one year earlier, SNPP up


def main() -> int:
    cfg = load_config()
    oc = cfg["observation"]
    det = pd.read_parquet(resolve(cfg, "interim") / "detections.parquet").reset_index(drop=True)
    proc = ROOT / "data" / "processed"
    a = pd.read_parquet(proc / "assignments.parquet")
    objs = pd.read_parquet(proc / "objects.parquet").set_index("object_id")
    assert (a["det_id"].to_numpy() == det["det_id"].to_numpy()).all(), "assignments not aligned with detections"
    end_date = det["ts_utc"].max().tz_convert("Asia/Kolkata").date()

    passes, pid = build_passes(det, oc["pass_gap_min"])
    src = objs[objs["state"] == "SOURCE"].copy()
    src["first_date"] = pd.to_datetime(src["first_t"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata").dt.date
    sats = sorted(det["satellite"].unique())
    print(f"{len(passes):,} passes; {len(src)} SOURCE objects")

    opp = opportunities(src, det, pid, oc["opportunity_radius_km"])
    # Expected slots per satellite per day: MEASURED as the dry-season mean of observed passes per
    # object-day (days with at least one observation of that satellite at that object, SNPP outage excluded).
    pre = build_ledger(src, passes, opp, a, pid, {s: 0 for s in sats}, end_date, sats)
    pre["n_obs"] = pre["n_detected"] + pre["n_no_detection"]
    mm = pd.to_datetime(pre["obs_date"]).dt.strftime("%m")
    dry = pre[mm.isin(oc["expected_from_months"]) & (pre["n_obs"] > 0)]
    exp_mean = dry.groupby("satellite")["n_obs"].mean()
    expected = {s: max(1, int(round(v))) for s, v in exp_mean.items()}
    print("expected slots/day:", expected, "(dry-season means", exp_mean.round(2).to_dict(), ")")

    led = build_ledger(src, passes, opp, a, pid, expected, end_date, sats)
    led.to_parquet(proc / "observation_daily.parquet", index=False)
    led["month"] = pd.to_datetime(led["obs_date"]).dt.strftime("%Y-%m")
    led["n_obs"] = led["n_detected"] + led["n_no_detection"]

    # --- Diagnostic 1: coverage by month and satellite (share of expected slots observed)
    g = led.groupby(["month", "satellite"])[["n_obs", "n_unobserved"]].sum()
    cov = (g["n_obs"] / (g["n_obs"] + g["n_unobserved"])).unstack().round(3)

    # --- Diagnostic 2: the SNPP outage vs the same window a year earlier
    def window(lo, hi):
        w = led[(pd.to_datetime(led["obs_date"]) >= lo) & (pd.to_datetime(led["obs_date"]) <= hi)]
        t = w.groupby("satellite")[["n_detected", "n_no_detection", "n_unobserved"]].sum()
        t["coverage"] = (t["n_detected"] + t["n_no_detection"]) / t.sum(axis=1)
        per_obj = w.groupby("object_id")[["n_obs", "n_unobserved"]].sum()
        c = per_obj["n_obs"] / (per_obj["n_obs"] + per_obj["n_unobserved"])
        return t, c
    t_out, c_out = window(*OUTAGE)
    t_ctl, c_ctl = window(*CONTROL)
    p_out = posterior(led[(pd.to_datetime(led["obs_date"]) >= OUTAGE[0]) & (pd.to_datetime(led["obs_date"]) <= OUTAGE[1])])
    p_ctl = posterior(led[(pd.to_datetime(led["obs_date"]) >= CONTROL[0]) & (pd.to_datetime(led["obs_date"]) <= CONTROL[1])])

    # --- Diagnostic 3: corroboration conditioned on opportunity (the test parked from Phase 2).
    # For each SOURCE detection pass of satellite A and each OTHER satellite B that had an opportunity
    # at the same object: did B detect it? Split by lag between the two passes.
    own = pd.DataFrame({"object_id": a["object_id"], "pass_id": pid}).drop_duplicates()
    own = own[own["object_id"].isin(src.index)]
    own["det"] = True
    allobs = pd.concat([opp, own[["object_id", "pass_id"]]]).drop_duplicates().merge(own, how="left")
    allobs["det"] = allobs["det"].fillna(False).astype(bool)
    allobs = allobs.join(passes[["satellite", "t_mid"]], on="pass_id")
    A = allobs[allobs["det"]][["object_id", "satellite", "t_mid"]]
    B = allobs[["object_id", "satellite", "t_mid", "det"]]
    rows = []
    for oid, ga in A.groupby("object_id"):
        gb = B[B["object_id"] == oid]
        ta, sa = ga["t_mid"].to_numpy(), ga["satellite"].to_numpy()
        tb, sb, db = gb["t_mid"].to_numpy(), gb["satellite"].to_numpy(), gb["det"].to_numpy()
        lag = np.abs(tb[None, :] - ta[:, None]) / 60
        other = sb[None, :] != sa[:, None]
        for lo, hi, name in ((1, 60, "<= 60 min"), (360, 1080, "6-18 h"), (1380, 1500, "~24 h")):
            m = other & (lag >= lo) & (lag <= hi)
            if m.any():
                rows.append({"lag": name, "opportunities": int(m.sum()), "detected": int((m & db[None, :]).sum())})
    corr = pd.DataFrame(rows).groupby("lag", sort=False).sum()
    corr["P(B detects | B could see)"] = corr["detected"] / corr["opportunities"]

    # --- Gate 4 figure: three-band timeline through the outage, for the busiest SOURCE with SNPP data
    oid = led[led["satellite"] == "SNPP"].groupby("object_id")["n_detected"].sum().idxmax()
    L = led[(led["object_id"] == oid) & (pd.to_datetime(led["obs_date"]) >= "2026-03-15")
            & (pd.to_datetime(led["obs_date"]) <= "2026-07-15")].copy()
    fig, axes = plt.subplots(len(sats), 1, figsize=(12, 1.1 * len(sats) + 1.2), sharex=True)
    colors = {"det": "#b8420f", "nod": "#f2c9a0", "un": "#9aa0a6"}
    for ax, s in zip(axes, sats):
        r = L[L["satellite"] == s].set_index(pd.to_datetime(L.loc[L["satellite"] == s, "obs_date"]))
        x = r.index
        ax.bar(x, r["n_detected"], width=1, color=colors["det"], label="DETECTED")
        ax.bar(x, r["n_no_detection"], bottom=r["n_detected"], width=1, color=colors["nod"], label="OBSERVED_NO_DETECTION")
        ax.bar(x, r["n_unobserved"], bottom=r["n_detected"] + r["n_no_detection"], width=1, color=colors["un"],
               hatch="///", edgecolor="white", linewidth=0, label="NOT_OBSERVED")
        ax.set_ylabel(s, rotation=0, ha="right", va="center")
        ax.set_yticks([])
        ax.axvspan(pd.Timestamp(OUTAGE[0]), pd.Timestamp(OUTAGE[1]), color="k", alpha=0.06)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
    axes[0].legend(ncol=3, loc="lower left", bbox_to_anchor=(0, 1.02), frameon=False, fontsize=9)
    o = objs.loc[oid]
    fig.suptitle(f"MEDIUM-tier ledger (activity-based opportunity - CIRCULAR comparison arm, not the orbital ledger), SOURCE object {oid} ({o['lat']:.3f}N {o['lon']:.3f}E) - shaded: SNPP outage "
                 f"{OUTAGE[0]}..{OUTAGE[1]}", fontsize=10, x=0.01, ha="left")
    fig.tight_layout()
    figdir = ROOT / "docs" / "figures"
    figdir.mkdir(parents=True, exist_ok=True)
    fig.savefig(figdir / "ledger_timeline.png", dpi=130)

    Lh = ["# Phase 4 — observation ledger note", "",
          "> **Superseding design, pre-registered 2026-09-28:** [`prereg_phase4_opportunity.md`](prereg_phase4_opportunity.md) "
          "(SHA-256 in `prereg_phase4_opportunity.sha256`).",
          "> The MEDIUM tier described below measures regional detection activity, not observation opportunity. Opportunity "
          "is split into **orbital** (answerable for VIIRS from the 16-day repeat; built as arm P, `phase4b_pass_schedule.md`) "
          "and **atmospheric** (not answerable: no cloud data). Regional activity becomes a qualifier of PASS_NO_DETECTION.",
          "> Claim, narrowed: *\"We know when no satellite passed. When one passed and nothing was detected across the region, "
          "we flag that as ambiguous between cloud and a genuine regional stand-down, and say so rather than guessing.\"* "
          "Everything below documents the MEDIUM-tier ledger, which Experiment A reports only as the arm labelled **circular**.", "",
          f"Run {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}. {len(src)} SOURCE objects (d_norm 3.0, as of "
          f"{end_date}); {len(led):,} daily rows; ledger backfilled from each object's first detection. Opportunity tier: "
          f"MEDIUM (pass had a detection within {oc['opportunity_radius_km']} km).", "",
          "Epistemic labels: **[DATA]** measured · **[INFERENCE]** interpretation.", "",
          "## Expected slots (measured, not assumed)", "",
          f"**[DATA]** Dry-season ({', '.join(oc['expected_from_months'])}) mean observed passes per object-day, by "
          f"satellite: {exp_mean.round(2).to_dict()}; rounded to {expected}.", "",
          "## 1. Coverage is coupled to season (and so to detection activity)", "",
          "**[DATA]** Share of expected slots observed, by month:", "", _md(cov), "",
          "**[INFERENCE]** Orbits do not change with the season, so a working satellite's true opportunity is roughly "
          "constant. Monsoon dips in the working satellites' columns are the MEDIUM tier reading *no detections within "
          f"{oc['opportunity_radius_km']} km* as *could not see*. That behaves like a crude cloud proxy (a cloudy region "
          "yields no detections), which suppresses false alarms, but it also cannot see a regional shutdown (all sources "
          "within the radius stop -> NOT_OBSERVED -> UNCERTAIN, never CHANGED). Experiment A strata defined by this "
          "coverage are partly strata of detection activity. See decision point in the session report.", "",
          "## 2. The SNPP outage: partial loss, measured", "",
          f"**[DATA]** Outage window {OUTAGE[0]}..{OUTAGE[1]}:", "", _md(t_out.round(3)), "",
          f"**[DATA]** Same window one year earlier ({CONTROL[0]}..{CONTROL[1]}), SNPP working:", "", _md(t_ctl.round(3)), "",
          f"**[DATA]** Per-object coverage (all satellites): outage median {c_out.median():.3f} "
          f"(objects with zero coverage: {(c_out == 0).sum()} of {len(c_out)}); a year earlier median {c_ctl.median():.3f}. "
          f"Posterior theta_mean, median over objects: outage {p_out['theta_mean'].median():.3f}, "
          f"a year earlier {p_ctl['theta_mean'].median():.3f}.", "",
          "**[INFERENCE]** The SNPP outage removes one satellite's slots entirely (NOT_OBSERVED), while the others keep "
          "observing: reduced but non-zero coverage. The 2025 window is the same-season control for Experiment A; "
          "comparing April vs May 2026 would mix the outage with the dry-season wind-down.", "",
          "## 3. Corroboration conditioned on opportunity (parked from Phase 2)", "",
          "For SOURCE objects: when satellite A detects the object, and another satellite B had an opportunity at the "
          "same object at a given lag, how often did B detect it?", "", _md(corr.round(3)), "",
          "**[INFERENCE]** If the <= 60 min rate is close to the 6-18 h and ~24 h rates, cross-satellite 'corroboration' "
          "at 60 min is mostly persistence (the source is simply still there) rather than independent confirmation of a "
          "specific detection. SOURCE objects are persistent by selection, so this is the population where the two are "
          "hardest to separate. The opportunity itself is MEDIUM-tier and inherits the coupling in section 1.", "",
          "## Gate 4", "",
          f"Three-band timeline for SOURCE object {oid}: `docs/figures/ledger_timeline.png`.", ""]
    addenda = ROOT / "docs" / "phase4_ledger_note_addenda.md"          # hand-written findings, kept across reruns
    extra = addenda.read_text(encoding="utf-8") if addenda.exists() else ""
    (ROOT / "docs" / "phase4_ledger_note.md").write_text("\n".join(Lh) + "\n" + extra, encoding="utf-8")
    print("wrote docs/phase4_ledger_note.md and docs/figures/ledger_timeline.png")
    print(corr)
    print(t_out.round(3)); print(t_ctl.round(3))
    return 0


if __name__ == "__main__":
    sys.exit(main())
