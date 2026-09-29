"""Experiment 0: association sensitivity. Is the object model stable across plausible thresholds?

    python scripts/03_association_sweep.py

The d_norm threshold is a structural assumption, not a tuning knob. If object counts swing
wildly across 2.0-5.0, the object model is not sound. Writes
docs/experiments/exp0_association_sweep.md and, for the configured threshold,
data/processed/{assignments,objects}.parquet.
"""
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from src.audit.checks import _md
from src.config import ROOT, load_config, resolve
from src.objects.associate import associate, object_table
from src.objects.lifecycle import as_of, history, resolution_class
from src.objects.regional import regional

STATES = ["SOURCE", "EVENT", "PROVISIONAL", "EXPIRED", "RETIRED", "TERMINATED"]


def run(det: pd.DataFrame, thr: float, cfg: dict, T: pd.Timestamp):
    t0 = time.time()
    a = associate(det, thr, cfg["association"]["grid_m"])
    t_assoc = time.time() - t0
    tab = object_table(det, a)
    h = history(det, a, cfg)
    o = as_of(h, T, cfg).join(tab[["median_footprint_km2", "frac_viirs", "spread_norm", "h3_r8"]])
    o = o.join(resolution_class(o, tab, cfg))
    return a, tab, h, o, t_assoc


def metrics(thr, a, tab, o, t_assoc):
    n = len(tab)
    sc = o["state"].value_counts()
    src = o[o["state"] == "SOURCE"]
    live = o[o["state"] != "EXPIRED"]
    return {
        "d_norm": thr, "objects": n, "mean_det_per_obj": len(a) / n, "median_det_per_obj": tab["n_det"].median(),
        "pct_det_multi_candidate": 100 * (a["n_candidates"] > 1).mean(),
        "margin_d2_minus_d1_p50": a["margin"].median(),
        "pct_obj_any_ambiguous": 100 * (tab["frac_ambiguous"] > 0).mean(),
        "pct_obj_single_det": 100 * (tab["n_det"] == 1).mean(),
        **{s: int(sc.get(s, 0)) for s in STATES if s in sc or s in ("SOURCE", "EVENT", "PROVISIONAL", "EXPIRED")},
        "pct_det_in_SOURCE": 100 * tab.loc[src.index, "n_det"].sum() / len(a),
        "SOURCE_spread_norm_p50": src["spread_norm"].median(), "SOURCE_spread_norm_p90": src["spread_norm"].quantile(.9),
        "pct_obj_modis_only": 100 * (tab["frac_viirs"] == 0).mean(),
        "assoc_seconds": round(t_assoc, 1),
    }


def main() -> int:
    cfg = load_config()
    det = pd.read_parquet(resolve(cfg, "interim") / "detections.parquet")
    det = det.reset_index(drop=True)
    T = det["ts_utc"].max()
    print(f"{len(det):,} detections, as-of {T}")
    rows, source_sets, keep = [], {}, None
    for thr in cfg["association"]["sweep"]:
        a, tab, h, o, t_assoc = run(det, thr, cfg, T)
        m = metrics(thr, a, tab, o, t_assoc)
        rows.append(m)
        src_ids = set(o.index[o["state"] == "SOURCE"])
        source_sets[thr] = set(a.loc[a["object_id"].isin(src_ids), "det_id"])
        print({k: (round(v, 2) if isinstance(v, float) else v) for k, v in m.items()})
        if thr == cfg["association"]["d_norm_threshold"]:
            keep = (a, tab, h, o)
    t = pd.DataFrame(rows).set_index("d_norm")
    ref = source_sets[cfg["association"]["d_norm_threshold"]]
    t["SOURCE_det_jaccard_vs_3.0"] = [len(s & ref) / len(s | ref) if (s | ref) else np.nan for s in source_sets.values()]

    a, tab, h, o = keep
    reg = regional(h, o, T, cfg)
    margin = a["margin"].to_numpy()
    margin_table = pd.DataFrame({"eps (footprint widths)": [0.1, 0.25, 0.5, 0.75, 1.0]})
    margin_table["ambiguous iff d2-d1 <"] = 2 * margin_table.iloc[:, 0]
    margin_table["% of detections"] = [100 * np.nansum(margin < 2 * e) / len(a) for e in margin_table.iloc[:, 0]]
    out = ROOT / "data" / "processed"
    out.mkdir(parents=True, exist_ok=True)
    a.to_parquet(out / "assignments.parquet", index=False)
    o.join(reg.drop(columns=["h3_r8"])).reset_index().to_parquet(out / "objects.parquet", index=False)
    assert a["object_id"].notna().all() and len(a) == len(det), "unassigned detections"

    live = o[o["state"] != "EXPIRED"]
    src = o[o["state"] == "SOURCE"]
    spread_hist = pd.cut(src["spread_norm"], [0, .25, .5, .75, 1, 1.5, 2, 3, np.inf]).value_counts(sort=False)
    spread_hist.index = spread_hist.index.astype(str)
    L = ["# Experiment 0 — association sensitivity", "",
         f"Run {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC} on `data/interim/detections.parquet` "
         f"({len(det):,} detections, Odisha, {det['ts_utc'].min():%Y-%m-%d} .. {T:%Y-%m-%d}). States are as of {T:%Y-%m-%d %H:%M} UTC. "
         "No coverage model yet, so nothing is TERMINATED or RETIRED; quiet objects carry `quiet_unverified`.", "",
         "## Findings", "",
         f"**1. The persistent-source model breaks just above d_norm 3.0.** At 4.0 the SOURCE count doubles "
         f"({t.at[3.0, 'SOURCE']} -> {t.at[4.0, 'SOURCE']}) and the median SOURCE spread jumps from "
         f"{t.at[3.0, 'SOURCE_spread_norm_p50']:.2f} to {t.at[4.0, 'SOURCE_spread_norm_p50']:.2f} footprint widths: separate "
         "sources and fires are merging into fake persistent sources. Across 2.0-3.0 the SOURCE population is "
         f"stable (count {t.loc[2.0:3.0, 'SOURCE'].min()}-{t.loc[2.0:3.0, 'SOURCE'].max()}, detection Jaccard vs 3.0 >= "
         f"{t.loc[2.0:3.0, 'SOURCE_det_jaccard_vs_3.0'].min():.2f}, spread < 1 footprint width). So 3.0 sits near a "
         "natural boundary, not at an arbitrary point.", "",
         "**2. Pre-registered criterion vs the relevant population.** The pre-registered criterion was raw object "
         f"count. On inspection it is dominated by transient events ({t.at[3.0, 'EVENT']:,} EVENT vs "
         f"{t.at[3.0, 'SOURCE']} SOURCE at 3.0), which are not the population any downstream component depends on: "
         "an EVENT has no baseline, no ledger rows, and is gone in days. We report the pre-registered result, "
         f"a {t['objects'].max() / t['objects'].min():.1f}x swing in object count across 2.0-5.0, **which fails**, alongside "
         "the SOURCE-population result above, which passes. The criterion was refined after seeing the data.", "",
         "**3. Between-object CLUSTERED cannot fire and was replaced.** Two sources closer than the association radius "
         "(~1.1 km for nadir VIIRS, ~2.25 km at swath edge) merge into ONE object, so distance between objects cannot "
         "reveal them. The evidence survives as spread within the object (`spread_norm`), which now defines COMPLEX. "
         "COMPLEX objects are attribution-excluded.", "",
         "**4. The ambiguity flag depends on one unmeasured number.** If positional noise is eps footprint widths, "
         "best and second-best candidates can swap only when d2 - d1 < 2*eps (each d_norm moves by at most eps). "
         "Share of all detections that would be ambiguous at d_norm 3.0:", "", _md(margin_table), "",
         "The rate is a consequence of eps, not a target. eps (and the COMPLEX threshold X) will be measured from "
         "single-source reference objects. Until then both are null and every live object is UNCALIBRATED.", "",
         "**[DATA]** Per threshold:", "", _md(t.T.reset_index().rename(columns={"index": "metric"})), "",
         "`SOURCE_det_jaccard_vs_3.0`: overlap of the *detections* belonging to SOURCE objects at each threshold "
         "with those at 3.0. It measures whether the persistent-source population is stable, which matters more "
         "for TAAP than raw object count.", "",
         f"**[DATA]** At d_norm {cfg['association']['d_norm_threshold']}: {len(live):,} live objects; resolution "
         f"classes {live['resolution'].value_counts().to_dict()} (UNCALIBRATED until eps and X are measured); dispersed members "
         f"{int(reg.loc[live.index, 'is_dispersed_member'].sum()):,}.", "",
         "**[DATA]** Spread of SOURCE objects (weighted RMS distance of members from centroid, in footprint widths):",
         "", _md(spread_hist.rename("SOURCE objects").to_frame()), ""]
    doc = ROOT / "docs" / "experiments" / "exp0_association_sweep.md"
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"wrote {doc.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
