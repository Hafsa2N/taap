"""Assemble docs/audit_note.md from the checks."""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from src.audit import checks as C
from src.ingest.corroborate import corroborate, corroboration_sweep

LABELS = ("Epistemic labels: **[DATA]** measured from this pull · **[PLAN]** threshold taken from the "
          "execution plan, not validated · **[INFERENCE]** interpretation, not measured.")


def _gap_finding(t: pd.DataFrame, window_s: float) -> list[str]:
    if t is None or t.empty:
        return []
    blind = t[t["p10"] > window_s]
    if blind.empty:
        return []
    return ["**FINDING [DATA]:** for " + ", ".join(f"{p} (median {m / 60:.0f} min)" for p, m in blind["median"].items())
            + f", even the 10th-percentile gap exceeds the {window_s / 60:.0f}-min window, so these pairs can "
            "never corroborate each other at the current setting.", ""]


def acfg_months(cfg: dict) -> str:
    return ", ".join(cfg["audit"]["did_placebo_months"])


def run_audit(df: pd.DataFrame, quarantine: pd.DataFrame, cfg: dict,
              manifest: pd.DataFrame | None = None) -> tuple[str, dict, pd.DataFrame]:
    a, cc = cfg["audit"], cfg["corroboration"]
    g = C.gate(df, a)
    res = {"gate": g}
    if g["n"] == 0:
        return _render(cfg, res, df, quarantine, manifest), res, df

    df = corroborate(df, cc["radius_m"], cc["window_s"])
    res.update(
        q1=C.q1_type(df, a), q2=C.q2_foldover(df, a), q3=C.q3_saturation_confidence(df),
        q4=C.q4_version(df, a), q5=C.q5_seasonality(df, a),
        dn=C.daynight_consistency(df),
        gaps=C.cross_satellite_gaps(df, cc["radius_m"], a["gap_probe_max_s"], cc["window_s"]),
        satmonths=C.satellite_months(df),
        corr_rate=float((df["n_confirming_sensors"] > 1).mean()),
        corr_sweep=corroboration_sweep(df, cc["radius_m"], cc["sweep_min"]),
    )
    return _render(cfg, res, df, quarantine, manifest), res, df


def _render(cfg, res, df, quarantine, manifest) -> str:
    g, a, cc = res["gate"], cfg["audit"], cfg["corroboration"]
    L = [f"# TAAP audit note — {cfg['aoi']['name']}", "",
         f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC}. "
         f"bbox {cfg['aoi']['bbox']} · requested {cfg['dates']['start']} .. {cfg['dates']['end']}.", "",
         LABELS, ""]

    L += ["## 0. What was ingested", ""]
    if manifest is not None and not manifest.empty:
        m = manifest.groupby(["source", "version_class"]).agg(files=("file", "size"), rows=("rows", "sum"),
                                                               empty=("status", lambda s: (s == "EMPTY").sum()),
                                                               first=("start", "min"), last=("start", "max"))
        L += ["**[DATA]** Raw chunks by source (from data/MANIFEST.csv):", "", C._md(m), ""]
    L += [f"**[DATA]** Valid detections after normalisation: **{g['n']:,}**; quarantined rows: "
          f"**{len(quarantine):,}**; span {g['span_days']} days.", ""]
    if len(quarantine):
        L += ["Quarantine reasons:", "", C._md(quarantine["reason"].value_counts().rename("n").to_frame()), ""]
    if g["n"]:
        flags = df["qc_flags"].str.split(";").explode()
        flags = flags[flags != ""].value_counts().rename("n").to_frame()
        L += ["**[DATA]** Fields nulled (row kept):", "", C._md(flags), ""]
        L += ["**[DATA]** Detections per satellite per month — a column dropping to zero is a sensor "
              "outage the observation ledger must know about:", "", C._md(res["satmonths"]), ""]

    if g["n"]:
        q1, q2, q3, q4, q5 = res["q1"], res["q2"], res["q3"], res["q4"], res["q5"]
        L += ["## Q1 — Is the `type` column usable?", "",
              "**[DATA]** Fraction of rows with `type` populated:", "", C._md(q1["populated"]), ""]
        for fam, t in q1.get("monthly", {}).items():
            L += [f"**[DATA]** {fam} monthly share by type (typed rows only):", "", C._md(t), ""]
        for fam, y in q1.get("yoy", {}).items():
            L += [f"**[DATA]** {fam} same-calendar-month share, one year apart (SP rows only; months with >= 50 typed rows):",
                  "", C._md(y), ""]
        if q1["steps"]:
            st = pd.DataFrame(q1["steps"]).T
            L += ["**[DATA]** Step test per series. A share counts as a step if it moves > "
                  f"{a['type_step_ratio']}x AND by > {a['type_step_min_abs']} between the same calendar month "
                  "in consecutive years **[PLAN thresholds]**. The first version scanned along the calendar "
                  "and flagged the monsoon-to-dry-season transition as a step; that detector measured "
                  "seasonality, not labelling, and was replaced after seeing this data (thresholds unchanged).",
                  "", C._md(st), ""]
        L += [f"**DECISION:** {q1['decision']}", ""]

        L += ["## Q2 — Does ΔBT45 separate anything? (VIIRS only)", "",
              f"**[DATA]** VIIRS detections with both BTs: {q2['n_viirs']:,}. "
              f"Foldover-suspected fraction: **{q2['foldover_frac']:.5f}** "
              f"(keep threshold {a['foldover_keep_fraction']} **[PLAN]**).", "",
              C._md(q2["state_counts"]), "", "ΔBT (I4 − I5) histogram, K:", "", C._md(q2["hist"]),
              f"\n{q2['below_hist']:,} rows below −60 K.", "",
              "MODIS rows are excluded: the foldover rule describes VIIRS I-band behaviour.", "",
              f"**DECISION:** {q2['decision']}", ""]

        L += ["## Q3 — Do saturated detections carry high confidence? (VIIRS only)", "",
              "**[DATA]** Confidence class distribution by saturation state (rows sum to 1):", "",
              C._md(q3["table"]), "", f"**DECISION:** {q3['decision']}", ""]

        L += ["## Q4 — Is there an NRT / standard-product boundary?", "",
              "**[DATA]** Date range per satellite and processing path:", "", C._md(q4["bounds"]), "",
              "**[DATA]** Version strings:", "", C._md(q4["versions"]), ""]
        sm = q4.get("same_month")
        if sm is not None:
            L += ["### Same-month comparison, NOAA-21 as control", "",
                  "SP and NRT never overlap in time, so a direct SP-vs-NRT comparison is confounded with "
                  "season. Each NRT month is compared with the same calendar month one year earlier (SP). "
                  "NOAA-21 is NRT in both years and estimates genuine year-to-year change. "
                  "`path_ratio` = (sat now / sat a year ago) ÷ (NOAA-21 now / NOAA-21 a year ago); 1 = no "
                  "processing-path effect on volume.", "",
                  "**What the tests can and cannot show.** The unit test plants a known effect and recovers "
                  "it, which proves the *estimator is implemented correctly*. It says nothing about the "
                  "*identifying assumption*: that, absent the switch, the treated satellites and NOAA-21 "
                  "would have moved alike year over year (parallel trends). NOAA-21 is the one satellite with "
                  "no standard product, a sign its product is less mature, so its own drift is a real threat. "
                  "The placebo below probes that assumption; it cannot prove it.", "",
                  "**[DATA] Placebo, parallel-trends test** — month pairs a year apart with NO path change "
                  f"(treated SP both years, NOAA-21 NRT both years), months {acfg_months(cfg)}. Expected ≈ 1. "
                  f"Pass band {cfg['audit']['did_placebo_band']} **[PLAN — fixed before seeing data]**:", "",
                  C._md(sm["placebo_pool"]), "",
                  "**[DATA] Empirical null** — per-month placebo ratios over *every* eligible no-change "
                  "month. This is how far the design moves with no treatment:", "", C._md(sm["null"]), "",
                  "**[DATA] Main estimate** — the SP→NRT switch, per satellite, VIIRS-only and all "
                  "treated pooled:", "", C._md(sm["main_pool"]), "",
                  "Per month:", "", C._md(sm["main"]), "",
                  "`ci_lo`/`ci_hi` are log-Poisson intervals. They assume independent detections, but one "
                  "fire yields many pixels, so they are **too narrow**. They are shown for reference; no "
                  "verdict uses them. Verdicts use the placebo band and the empirical null.", "",
                  "**[DATA] Control stability** — NOAA-21 / NOAA-20 monthly count ratio (same instrument, "
                  "same orbital plane). A trend here means the control was itself changing:", "",
                  C._md(sm["stability"]), "",
                  "**[DATA]** Per-detection properties in the compared months:", "", C._md(sm["dist"]), "",
                  "**[INFERENCE]** Residual limits: a satellite-specific change that coincides with the "
                  "switch (orbit drift, degradation) is indistinguishable from a path effect. MODIS is a "
                  "different instrument and orbit, so compare its row with the VIIRS rows before pooling.", ""]
        L += [
              f"**DECISION:** {q4['decision']}", ""]

        L += ["## Q5 — Do quarterly volumes shift more than 2×?", "",
              "**[DATA]** Raw counts are confounded by how many satellites were operating, so the "
              "decision uses detections per *satellite-day* (a satellite counts from its first to last "
              "detection in the pull). Quarters with < 45 days in the span are shown but excluded.", "",
              C._md(q5["table"]), "", f"**DECISION:** {q5['decision']}", ""]

        L += ["## Extra checks", "",
              "### Day/night flag vs IST clock", "",
              f"**[DATA]** FIRMS `daynight` agrees with IST 06:00–18:00 on **{res['dn']['agree']:.3f}** of "
              "rows. **[INFERENCE]** Near 1.0 means the UTC→IST conversion is right; the residue is dawn/dusk "
              "passes, since FIRMS uses solar zenith angle, not clock time.", "", C._md(res["dn"]["table"]), "",
              "### Corroboration window vs actual satellite spacing", "",
              f"**[DATA]** With radius {cc['radius_m']} m / window {cc['window_s']} s, "
              f"**{res['corr_rate']:.3%}** of detections are corroborated by another satellite.", "",
              f"**[DATA]** Time gaps between detections from *different* satellites within "
              f"{cc['radius_m']} m and {a['gap_probe_max_s']} s of each other"
              + (" (random sample)" if res["gaps"]["sampled"] else "") + ":", "",
              C._md(res["gaps"]["table"]), "",
              *_gap_finding(res["gaps"]["table"], cc["window_s"]),
              "**[DATA]** Corroboration-window sweep: share of detections with a neighbour within "
              f"{cc['radius_m']} m from a different satellite, and from the same satellite as a reference:", "",
              C._md(res["corr_sweep"]), "",
              "**[INFERENCE]** A plateau after ~60 min is expected whatever the sources do: the VIIRS "
              "constellation passes within ~50 min, and no satellite passes again until the next overpass "
              "cluster. So the plateau reflects the observing schedule. It cannot by itself show that "
              "corroboration is independent confirmation rather than recurrence. The discriminating test "
              "needs the Phase-4 ledger: count confirmation only when the second satellite could have seen "
              "the spot. The same-satellite rate at 15 min is neighbouring pixels of one fire in one "
              "overpass, not recurrence.", "",
              "**[INFERENCE]** If a satellite pair's median gap is well above the window, the plan's "
              "'seen twice within minutes' premise does not hold for that pair and the window "
              "should be revisited before Phase 3 relies on corroboration.", ""]

    L += ["## GATE", ""]
    if g["pass"]:
        L += [f"**GATE: PASS** — {g['n']:,} valid detections over {g['span_days']} days."]
    else:
        L += ["**GATE: NO-GO**", ""] + [f"- {r}" for r in g["reasons"]]
    L += ["", "Decisions to record before Phase 3: the five **DECISION** lines above."]
    return "\n".join(L) + "\n"
