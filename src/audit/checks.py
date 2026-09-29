"""Phase-1 audit: measurements that decide what gets built.

Each check returns a dict with the numbers, a markdown table, and a DECISION.
Thresholds come from config.yaml; they are plan choices, not validated values,
and the note says so.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.ingest.corroborate import candidate_pairs


def _md(df: pd.DataFrame, floatfmt: str = "{:.4g}") -> str:
    if df is None or df.empty:
        return "_(no rows)_"
    d = df.reset_index() if not isinstance(df.index, pd.RangeIndex) else df
    cols = [str(c) for c in d.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for row in d.itertuples(index=False):
        cells = [floatfmt.format(v) if isinstance(v, (float, np.floating)) and not pd.isna(v)
                 else ("" if pd.isna(v) else str(v)) for v in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _month(df: pd.DataFrame) -> pd.Series:
    return df["ts_utc"].dt.tz_localize(None).dt.to_period("M").astype(str)


# ------------------------------------------------------------------ Q1 type

def q1_type(df: pd.DataFrame, acfg: dict) -> dict:
    pop = df.groupby(["sensor_family", "version_class"])["fire_type"].apply(
        lambda s: s.notna().mean()).rename("frac_type_populated").to_frame()
    typed = df[df["fire_type"].notna()].copy()
    res = {"populated": pop}
    if typed.empty:
        res["decision"] = "DROP the type-based labelling function: `type` is not populated in this pull."
        res["steps"] = {}
        return res
    typed["month"] = _month(typed)
    steps, tables, yoy_tables = {}, {}, {}
    for fam, g in typed.groupby("sensor_family"):
        n = g.groupby("month").size()
        shares = pd.crosstab(g["month"], g["fire_type"], normalize="index")
        tables[fam] = shares.add_prefix("type_").assign(rows=n)
        # Type shares are strongly seasonal (static industrial sources dominate the monsoon), so a
        # step scan along the calendar finds the season, not a labelling change. Compare each
        # month with the same calendar month a year later instead. Same thresholds as before.
        yoy = []
        for m in shares.index:
            later = str(pd.Period(m, "M") + 12)
            if later in shares.index and n[m] >= 50 and n[later] >= 50:
                for t in (0, 2):
                    if t in shares:
                        a, b = shares.at[m, t], shares.at[later, t]
                        lo, hi = sorted([a, b])
                        r = np.inf if lo == 0 and hi > 0 else (hi / lo if lo > 0 else 1.0)
                        yoy.append({"type": t, "earlier": m, "later": later, "share_earlier": a,
                                    "share_later": b, "ratio": r,
                                    "step": bool(r > acfg["type_step_ratio"] and abs(b - a) > acfg["type_step_min_abs"])})
        yoy = pd.DataFrame(yoy)
        yoy_tables[fam] = yoy
        for t in (0, 2):
            sub = yoy[yoy["type"] == t] if len(yoy) else yoy
            steps[f"{fam} type={t}"] = {"step": bool(len(sub) and sub["step"].any()),
                                         "month_pairs": len(sub),
                                         "max_ratio": sub["ratio"].max() if len(sub) else np.nan,
                                         "max_abs_diff": (sub["share_later"] - sub["share_earlier"]).abs().max()
                                         if len(sub) else np.nan}
    res["monthly"] = tables
    res["yoy"] = yoy_tables
    res["steps"] = steps
    stepped = [k for k, v in steps.items() if v["step"]]
    nrt_missing = pop.xs("NRT", level="version_class", drop_level=False)["frac_type_populated"].lt(0.5).any()         if "NRT" in pop.index.get_level_values("version_class") else False
    # Label coverage matters more than stability. If `type` is missing from NRT rows, a labelling
    # function built on it abstains on every NRT detection (the recent tail and all of NOAA-21),
    # so its coverage is correlated with satellite and period: a systematic gap, not random.
    if nrt_missing:
        res["decision"] = ("DROP the type-based labelling function; retain the column for audit only. `type` is "
                           "absent from NRT rows, so the function would label SP rows and abstain on the rest, and "
                           "that coverage correlates with satellite (all of NOAA-21) and period (the recent tail). "
                           + (f"Separately, a same-month step was flagged in {', '.join(stepped)}." if stepped else
                              "Where present, `type` is stable year on year (no same-month step)."))
    elif stepped:
        res["decision"] = (f"DROP the type-based labelling function: same-month step detected in {', '.join(stepped)}.")
    else:
        res["decision"] = "KEEP the type-based labelling function: populated everywhere and no step detected."
    return res


# ------------------------------------------------------------------ Q2 foldover

def q2_foldover(df: pd.DataFrame, acfg: dict) -> dict:
    v = df[(df["sensor_family"] == "VIIRS") & df["bt_mir"].notna() & df["bt_tir"].notna()]
    n = len(v)
    counts = v["saturation_state"].value_counts().rename("n").to_frame()
    frac = (v["saturation_state"] == "FOLDOVER_SUSPECTED").mean() if n else np.nan
    bins = np.arange(-60, 101, 10)
    hist = pd.cut(v["bt_diff"], bins).value_counts(sort=False).rename("n").to_frame()
    hist.index = hist.index.astype(str)
    below = (v["bt_diff"] < -60).sum()
    keep = n > 0 and frac > acfg["foldover_keep_fraction"]
    return {
        "n_viirs": n, "foldover_frac": frac, "state_counts": counts, "hist": hist,
        "below_hist": int(below),
        "decision": (f"KEEP `saturation_state` (foldover fraction {frac:.5f} > {acfg['foldover_keep_fraction']})."
                     if keep else
                     f"DELETE `saturation_state` now (foldover fraction {frac:.5f} <= "
                     f"{acfg['foldover_keep_fraction']}): the foldover branch it exists for is too rare to "
                     "separate anything. Do not build schema/tests/features for it. (Whether plain saturation "
                     "is worth keeping is Q3's question.)"),
    }


# ------------------------------------------------------------------ Q3 saturation vs confidence

def q3_saturation_confidence(df: pd.DataFrame, min_n: int = 30) -> dict:
    v = df[(df["sensor_family"] == "VIIRS") & df["saturation_state"].isin(["SATURATED", "NOMINAL"])]
    tab = pd.crosstab(v["saturation_state"], v["confidence_class"], normalize="index")
    n = v["saturation_state"].value_counts()
    tab = tab.add_prefix("conf_").assign(rows=n)
    n_sat = int(n.get("SATURATED", 0))
    if n_sat < min_n:
        return {"table": tab, "decision": f"INSUFFICIENT: only {n_sat} saturated VIIRS detections; "
                                          "cannot validate the threshold. Treat saturation as unvalidated."}
    g = lambda st, c: float(tab.loc[st, "conf_" + c]) if (st in tab.index and "conf_" + c in tab.columns) else 0.0
    ph_s, ph_n, pl_s, pl_n = g("SATURATED", "h"), g("NOMINAL", "h"), g("SATURATED", "l"), g("NOMINAL", "l")
    ok = ph_s > ph_n and pl_s <= pl_n
    # Redundancy: if "high" confidence is (almost) only ever given to saturated pixels, the check
    # is circular. NASA's VIIRS algorithm assigns "high" to saturated pixels, so agreement shows the
    # threshold reproduces NASA's flag, not that saturation carries extra information.
    h = v[v["confidence_class"] == "h"]
    p_sat_given_h = float((h["saturation_state"] == "SATURATED").mean()) if len(h) else np.nan
    redundant = ok and ph_s > 0.95 and p_sat_given_h > 0.95
    stats = (f"P(high|sat)={ph_s:.3f} vs P(high|nominal)={ph_n:.3f}; P(low|sat)={pl_s:.3f} vs {pl_n:.3f}; "
             f"P(sat|high)={p_sat_given_h:.3f}.")
    if redundant:
        decision = ("THRESHOLD CONSISTENT BUT REDUNDANT: VIIRS `high` confidence IS the saturation class by "
                    "definition (FIRMS FAQ: 'High confidence fire pixels are associated with day or nighttime "
                    "saturated pixels'). The 360 K threshold approximates NASA's own saturation test (" + stats
                    + ") A separate saturation feature would duplicate `confidence_class`; use that.")
    elif ok:
        decision = "THRESHOLD CONSISTENT: " + stats
    else:
        decision = "RE-TUNE OR DROP the saturation threshold: " + stats
    return {"table": tab, "p_sat_given_h": p_sat_given_h, "redundant": redundant, "decision": decision}


# ------------------------------------------------------------------ Q4 SP / NRT boundary

def q4_version(df: pd.DataFrame, acfg: dict) -> dict:
    d = df.assign(month=_month(df))
    by = pd.crosstab([d["satellite"], d["month"]], d["version_class"])
    bounds = df.groupby(["satellite", "version_class"])["ts_utc"].agg(["min", "max", "size"])
    bounds["min"] = bounds["min"].dt.strftime("%Y-%m-%d")
    bounds["max"] = bounds["max"].dt.strftime("%Y-%m-%d")
    versions = df.groupby(["sensor_family", "version_class"])["version"].agg(
        lambda s: ", ".join(sorted(s.dropna().astype(str).unique())[:8])).rename("version_strings").to_frame()
    # NOAA-21 is NRT-only, so on the full data "SP vs NRT" is partly "other satellites vs NOAA-21".
    # The boundary question is answered on the satellites that actually switch path.
    switching = df[df["satellite"] != CONTROL_SAT]
    classes = set(switching["version_class"].unique())
    both = {"SP", "NRT"} <= classes
    sm = same_month_did(df, acfg) if both else None
    if not both:
        decision = f"NO BOUNDARY (excluding {CONTROL_SAT}): only {sorted(classes)} in this pull."
    else:
        decision = ("BOUNDARY PRESENT (excluding NOAA-21): record `version_class` on every detection, "
                    "ablate it later, and never train across the boundary without an explicit check. ")
        if sm is not None:
            decision += sm["verdict"]
    return {"bounds": bounds, "versions": versions, "monthly": by, "boundary": both,
            "same_month": sm, "decision": decision}


CONTROL_SAT = "NOAA21"
VIIRS_TREATED = ("SNPP", "NOAA20")
DID_METRICS = {
    "median_frp": lambda g: g["frp"].median(),
    "frac_conf_high": lambda g: (g["confidence_class"] == "h").mean(),
    "median_bt_mir": lambda g: g["bt_mir"].median(),
    "night_frac": lambda g: (g["daynight"] == "N").mean(),
    "median_footprint_km2": lambda g: g["footprint_km2"].median(),
}


def _ratio(a, b, cn, cp, z=1.96) -> dict:
    """(a/b)/(cn/cp) with a log-Poisson CI. The CI assumes independent detections; fire
    detections cluster (one fire -> many pixels), so it is too narrow. Shown, never used for verdicts."""
    if min(a, b, cn, cp) <= 0:
        return {"path_ratio": np.nan, "ci_lo": np.nan, "ci_hi": np.nan}
    lr = np.log((a / b) / (cn / cp))
    se = np.sqrt(1 / a + 1 / b + 1 / cn + 1 / cp)
    return {"path_ratio": np.exp(lr), "ci_lo": np.exp(lr - z * se), "ci_hi": np.exp(lr + z * se)}


def _did_rows(cnt: pd.DataFrame, pairs: list[tuple[str, str]], treated: list[str]) -> pd.DataFrame:
    """cnt: satellite x month counts. pairs: (later_month, earlier_month)."""
    rows = []
    for now, prev in pairs:
        cn, cp = cnt.at[CONTROL_SAT, now], cnt.at[CONTROL_SAT, prev]
        for sat in treated:
            a, b = cnt.at[sat, now], cnt.at[sat, prev]
            rows.append({"later": now, "earlier": prev, "sat": sat, "n_earlier": b, "n_later": a,
                         "n21_earlier": cp, "n21_later": cn, **_ratio(a, b, cn, cp)})
    return pd.DataFrame(rows)


def _pool(rows: pd.DataFrame) -> pd.DataFrame:
    """Pool months per satellite, plus VIIRS-only and all-treated groups. MODIS is a different
    instrument and orbit; if it moves differently from SNPP/NOAA-20 that is diagnostic."""
    if rows.empty:
        return pd.DataFrame()
    ok = rows.dropna(subset=["path_ratio"])
    sats_all = sorted(ok["sat"].unique())
    groups = {s: [s] for s in sats_all}
    viirs = [s for s in VIIRS_TREATED if s in sats_all]
    if len(viirs) > 1:
        groups["VIIRS_TREATED"] = viirs
    if len(sats_all) > 1:
        groups["ALL_TREATED"] = sats_all
    out = []
    for name, sats in groups.items():
        g = ok[ok["sat"].isin(sats)]
        # Control rows repeat once per treated sat within a month, so summing over g
        # scales the control by the number of sats — the right denominator for a group sum.
        out.append({"group": name, "n_earlier": g["n_earlier"].sum(), "n_later": g["n_later"].sum(),
                    **_ratio(g["n_later"].sum(), g["n_earlier"].sum(),
                             g["n21_later"].sum(), g["n21_earlier"].sum())})
    return pd.DataFrame(out).set_index("group")


def control_stability(df: pd.DataFrame) -> pd.DataFrame:
    """Monthly NOAA-21 / NOAA-20 count ratio. Same instrument (VIIRS), same orbital plane, so the
    ratio should be roughly flat if NOAA-21's product was stable. A trend means the control was
    itself changing, which would bias the DiD."""
    cnt = pd.crosstab(_month(df).rename("month"), df["satellite"])
    if CONTROL_SAT not in cnt or "NOAA20" not in cnt:
        return pd.DataFrame()
    t = cnt[[CONTROL_SAT, "NOAA20"]].copy()
    t["n21_over_n20"] = t[CONTROL_SAT] / t["NOAA20"].replace(0, np.nan)
    return t


def same_month_did(df: pd.DataFrame, acfg: dict) -> dict:
    """Same-calendar-month, cross-year DiD of the SP->NRT switch, NOAA-21 as control, plus placebos.

    Main: each NRT month M/Y of the switching satellites vs M/Y-1 (SP). NOAA-21 is NRT both years.
        path_ratio = (N_sat[Y] / N_sat[Y-1]) / (N_N21[Y] / N_N21[Y-1]);  1 = no path effect.
    Placebo: month pairs a year apart in which NO satellite changes path (treated SP in both
        years, NOAA-21 NRT in both). The true effect is zero by construction, so placebo ratios
        measure how far the design moves with no treatment.
        * configured placebo months (default Sep-Dec) test parallel trends: each group's pooled
          placebo ratio must fall inside `did_placebo_band`;
        * all eligible placebo months give a per-satellite empirical null; the main estimate
          only counts as an effect if it falls outside that range.
    The estimator being arithmetically right (tests/test_audit.py plants and recovers an
    effect) says nothing about whether NOAA-21 is a valid counterfactual. The placebo probes that.
    """
    months = _month(df)
    cnt = pd.crosstab(df["satellite"], months)
    path = pd.crosstab(df["satellite"], months, values=df["version_class"], aggfunc="first")
    treated = sorted(set(cnt.index) - {CONTROL_SAT})
    empty = pd.DataFrame()
    if CONTROL_SAT not in cnt.index or not treated:
        return {"verdict": "Same-month comparison not computable: no NOAA-21 control in this pull.",
                "main": empty, "main_pool": empty, "placebo_pool": empty, "placebo_all": empty,
                "null": empty, "dist": empty, "stability": control_stability(df), "credible": False}
    cols = set(cnt.columns)

    def shift(m, k):
        return str(pd.Period(m, "M") + k)

    def paths(m):
        if m not in path.columns:
            return {}
        return {s: path.at[s, m] for s in cnt.index if pd.notna(path.at[s, m])}

    main_pairs, placebo_pairs = [], []
    for m in sorted(cols):
        p_now = paths(m)
        if any(p_now.get(s) == "NRT" for s in treated) and shift(m, -12) in cols:
            main_pairs.append((m, shift(m, -12)))
        later = shift(m, 12)
        if later in cols:
            p_later = paths(later)
            no_change = (all(p_now.get(s) == "SP" and p_later.get(s) == "SP" for s in treated)
                         and p_now.get(CONTROL_SAT) == "NRT" and p_later.get(CONTROL_SAT) == "NRT")
            if no_change:
                placebo_pairs.append((later, m))

    main = _did_rows(cnt, main_pairs, treated)
    placebo_all = _did_rows(cnt, placebo_pairs, treated)
    spec_months = set(acfg["did_placebo_months"])
    placebo_spec = placebo_all[placebo_all["earlier"].str[5:].isin(spec_months)] if len(placebo_all) else placebo_all
    main_pool, placebo_pool = _pool(main), _pool(placebo_spec)

    null = empty
    if len(placebo_all):
        null = placebo_all.dropna(subset=["path_ratio"]).groupby("sat")["path_ratio"].agg(
            n_months="size", null_min="min", null_median="median", null_max="max")

    lo, hi = acfg["did_placebo_band"]
    spec_lbl = ",".join(acfg["did_placebo_months"])
    parts = []
    identified: set[str] = set()
    if placebo_pool.empty:
        credible = False
        parts.append("PLACEBO NOT COMPUTABLE (no eligible no-change month pairs): parallel trends "
                     "untested; do not trust the main estimate.")
    else:
        passed = placebo_pool["path_ratio"].between(lo, hi)
        identified = set(placebo_pool.index[passed])
        bad = placebo_pool[~passed]
        credible = bad.empty
        # Pre-registered rule (all groups must pass) is reported as-is ...
        parts.append(
            f"PLACEBO (months {spec_lbl}, no path change), pre-registered all-groups rule: PASS, every "
            f"group within [{lo}, {hi}]." if credible else
            f"PLACEBO (months {spec_lbl}, no path change), pre-registered all-groups rule: FAIL for "
            + ", ".join(f"{g} x{r:.2f}" for g, r in bad["path_ratio"].items()) + ".")
        # ... and, separately, per group. A drifting CONTROL would move every treated group's placebo;
        # a failure confined to some groups points at those groups, not at the control.
        if not credible:
            parts.append("Per-group reading (rule added AFTER seeing this data): the control is shared, so "
                         "a failure confined to " + ", ".join(bad.index) + " implicates "
                         + ("that group" if len(bad) == 1 else "those groups")
                         + ", not NOAA-21. Estimates are treated as identified only for groups whose placebo "
                         "passed: " + (", ".join(sorted(identified)) or "none") + ".")
    if main_pool.empty:
        parts.append("Main estimate not computable (no NRT month with a prior-year counterpart).")
    else:
        effects = []
        for g, r in main_pool["path_ratio"].items():
            tag = "identified" if g in identified else "NOT identified"
            if g in null.index:
                outside = not (null.at[g, "null_min"] <= r <= null.at[g, "null_max"])
                effects.append(f"{g} x{r:.2f} [{tag}; {'OUTSIDE' if outside else 'inside'} placebo range "
                               f"{null.at[g, 'null_min']:.2f}-{null.at[g, 'null_max']:.2f}]")
            else:
                effects.append(f"{g} x{r:.2f} [{tag}]")
        parts.append("Main estimate: " + "; ".join(effects) + ".")
        if placebo_pool.empty:
            parts.append("Because the placebo could not be run, any apparent path effect is unidentified.")

    dist = []
    for now, prev in main_pairs:
        for m in (prev, now):
            for sat, g in df[months == m].groupby("satellite"):
                dist.append({"satellite": sat, "month": m, "path": g["version_class"].iloc[0],
                             "n": len(g), **{k: f(g) for k, f in DID_METRICS.items()}})
    return {"main": main, "main_pool": main_pool, "placebo_pool": placebo_pool,
            "placebo_all": placebo_all, "null": null,
            "dist": pd.DataFrame(dist).set_index(["satellite", "month"]) if dist else empty,
            "stability": control_stability(df), "credible": credible, "identified": sorted(identified),
            "verdict": " ".join(parts)}


# ------------------------------------------------------------------ Q5 seasonality

def q5_seasonality(df: pd.DataFrame, acfg: dict, min_days: int = 45) -> dict:
    d = df.assign(date=df["ts_utc"].dt.tz_localize(None).dt.normalize())
    d["quarter"] = d["date"].dt.to_period("Q").astype(str)
    days = pd.date_range(d["date"].min(), d["date"].max(), freq="D")
    qdays = pd.Series(days.to_period("Q").astype(str)).value_counts().rename("days_in_span")
    # Satellite-days: a satellite counts toward a quarter's effort from its first to last detection.
    sat_span = d.groupby("satellite")["date"].agg(["min", "max"])
    effort = pd.Series(0, index=qdays.index, dtype=float)
    for _, r in sat_span.iterrows():
        rng = pd.date_range(r["min"], r["max"], freq="D").to_period("Q").astype(str)
        effort = effort.add(pd.Series(rng).value_counts(), fill_value=0)
    t = d.groupby("quarter").size().rename("n").to_frame().join(qdays).join(effort.rename("sat_days"))
    t["per_day"] = t["n"] / t["days_in_span"]
    t["per_sat_day"] = t["n"] / t["sat_days"]
    t["night_frac"] = d.groupby("quarter")["daynight"].apply(lambda s: (s == "N").mean())
    full = t[t["days_in_span"] >= min_days]
    ratio = full["per_sat_day"].max() / full["per_sat_day"].min() if len(full) >= 2 and full["per_sat_day"].min() > 0 else np.nan
    monthly = d.groupby(d["date"].dt.to_period("M").astype(str)).size().rename("n").to_frame()
    need = bool(ratio > acfg["season_shift_ratio"]) if not np.isnan(ratio) else None
    return {"table": t, "ratio": ratio, "monthly": monthly,
            "decision": ("INSUFFICIENT: fewer than two quarters with enough days." if need is None else
                         f"PER-SEASON CALIBRATION REQUIRED: max/min quarterly rate per satellite-day = {ratio:.2f}x "
                         f"(> {acfg['season_shift_ratio']}x)." if need else
                         f"SINGLE CALIBRATOR OK: max/min quarterly rate per satellite-day = {ratio:.2f}x.")}


# ------------------------------------------------------------------ extra checks

def daynight_consistency(df: pd.DataFrame) -> dict:
    """FIRMS's own D/N flag vs local IST hour. Large disagreement => time handling bug."""
    h = df["hour_ist"]
    local_day = (h >= 6) & (h < 18)
    t = pd.crosstab(df["daynight"].fillna("?"), np.where(local_day, "IST 06-18", "IST 18-06"))
    known = df["daynight"].isin(["D", "N"])
    agree = ((df["daynight"] == "D") == local_day)[known].mean() if known.any() else np.nan
    return {"table": t, "agree": agree}


def cross_satellite_gaps(df: pd.DataFrame, radius_m: float, probe_s: float, window_s: float,
                         max_rows: int = 200_000, seed: int = 0) -> dict:
    """How far apart in time are nearby detections from different satellites?

    Tests the plan's premise that co-orbiting satellites see one fire 'within minutes'.
    If most VIIRS-VIIRS gaps exceed window_s, the corroboration window cannot link them.
    """
    sub = df if len(df) <= max_rows else df.sample(max_rows, random_state=seed)
    sub = sub.reset_index(drop=True)
    p = candidate_pairs(sub, radius_m, probe_s)
    if p.empty:
        return {"table": pd.DataFrame(), "sampled": len(sub) < len(df)}
    s = sub["satellite"].to_numpy()
    a, b = s[p["i"]], s[p["j"]]
    p["pair"] = np.where(a < b, a + "-" + b, b + "-" + a)
    t = p.groupby("pair")["dt_s"].agg(n="size", p10=lambda x: x.quantile(.1), median="median",
                                      p90=lambda x: x.quantile(.9))
    t["frac_within_window"] = p.groupby("pair")["dt_s"].apply(lambda x: (x <= window_s).mean())
    return {"table": t.sort_values("n", ascending=False), "sampled": len(sub) < len(df)}


def satellite_months(df: pd.DataFrame) -> pd.DataFrame:
    return pd.crosstab(_month(df).rename("month"), df["satellite"])


def gate(df: pd.DataFrame, acfg: dict) -> dict:
    n = len(df)
    span = (df["ts_utc"].max() - df["ts_utc"].min()).days + 1 if n else 0
    reasons = []
    if n < acfg["min_valid_detections"]:
        reasons.append(f"fewer than {acfg['min_valid_detections']:,} valid detections ({n:,})")
    if span < acfg["min_span_days"]:
        reasons.append(f"only {span} days of coverage (need >= {acfg['min_span_days']})")
    return {"pass": not reasons, "n": n, "span_days": span, "reasons": reasons}
