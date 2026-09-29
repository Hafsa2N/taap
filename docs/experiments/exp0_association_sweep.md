# Experiment 0 — association sensitivity

Run 2026-09-28 15:27 UTC on `data/interim/detections.parquet` (729,070 detections, Odisha, 2024-09-01 .. 2026-08-30). States are as of 2026-08-30 03:10 UTC. No coverage model yet, so nothing is TERMINATED or RETIRED; quiet objects carry `quiet_unverified`.

## Findings

**1. The persistent-source model breaks just above d_norm 3.0.** At 4.0 the SOURCE count doubles (303 -> 601) and the median SOURCE spread jumps from 0.81 to 1.79 footprint widths: separate sources and fires are merging into fake persistent sources. Across 2.0-3.0 the SOURCE population is stable (count 288-324, detection Jaccard vs 3.0 >= 0.91, spread < 1 footprint width). So 3.0 sits near a natural boundary, not at an arbitrary point.

**2. Pre-registered criterion vs the relevant population.** The pre-registered criterion was raw object count. On inspection it is dominated by transient events (30,588 EVENT vs 303 SOURCE at 3.0), which are not the population any downstream component depends on: an EVENT has no baseline, no ledger rows, and is gone in days. We report the pre-registered result, a 3.4x swing in object count across 2.0-5.0, **which fails**, alongside the SOURCE-population result above, which passes. The criterion was refined after seeing the data.

**3. Between-object CLUSTERED cannot fire and was replaced.** Two sources closer than the association radius (~1.1 km for nadir VIIRS, ~2.25 km at swath edge) merge into ONE object, so distance between objects cannot reveal them. The evidence survives as spread within the object (`spread_norm`), which now defines COMPLEX. COMPLEX objects are attribution-excluded.

**4. The ambiguity flag depends on one unmeasured number.** If positional noise is eps footprint widths, best and second-best candidates can swap only when d2 - d1 < 2*eps (each d_norm moves by at most eps). Share of all detections that would be ambiguous at d_norm 3.0:

| eps (footprint widths) | ambiguous iff d2-d1 < | % of detections |
|---|---|---|
| 0.1 | 0.2 | 5.756 |
| 0.25 | 0.5 | 13.89 |
| 0.5 | 1 | 26.23 |
| 0.75 | 1.5 | 36.79 |
| 1 | 2 | 45.29 |

The rate is a consequence of eps, not a target. eps (and the COMPLEX threshold X) will be measured from single-source reference objects. Until then both are null and every live object is UNCALIBRATED.

**[DATA]** Per threshold:

| metric | 2.0 | 2.5 | 3.0 | 4.0 | 5.0 |
|---|---|---|---|---|---|
| objects | 9.117e+04 | 6.974e+04 | 5.532e+04 | 3.738e+04 | 2.692e+04 |
| mean_det_per_obj | 7.997 | 10.45 | 13.18 | 19.5 | 27.09 |
| median_det_per_obj | 4 | 5 | 6 | 9 | 12 |
| pct_det_multi_candidate | 45.31 | 47.56 | 51.55 | 56.94 | 60.25 |
| margin_d2_minus_d1_p50 | 0.5764 | 0.7727 | 0.9808 | 1.346 | 1.817 |
| pct_obj_any_ambiguous | 53.56 | 61.81 | 68.35 | 78.11 | 83.83 |
| pct_obj_single_det | 21.28 | 16.77 | 13.66 | 9.296 | 6.699 |
| SOURCE | 324 | 288 | 303 | 601 | 995 |
| EVENT | 3.891e+04 | 3.453e+04 | 3.059e+04 | 2.381e+04 | 1.848e+04 |
| PROVISIONAL | 2.769e+04 | 2.039e+04 | 1.516e+04 | 8789 | 5297 |
| EXPIRED | 2.425e+04 | 1.454e+04 | 9268 | 4182 | 2145 |
| pct_det_in_SOURCE | 30.72 | 31.37 | 31.23 | 32.81 | 37.09 |
| SOURCE_spread_norm_p50 | 0.5456 | 0.6568 | 0.8122 | 1.795 | 2.262 |
| SOURCE_spread_norm_p90 | 0.7299 | 1.057 | 1.493 | 2.094 | 2.639 |
| pct_obj_modis_only | 0.09653 | 0.06452 | 0.05423 | 0.03478 | 0.01486 |
| assoc_seconds | 40.5 | 36.3 | 38.1 | 38.9 | 37.5 |
| SOURCE_det_jaccard_vs_3.0 | 0.9068 | 0.9471 | 1 | 0.8315 | 0.7174 |

`SOURCE_det_jaccard_vs_3.0`: overlap of the *detections* belonging to SOURCE objects at each threshold with those at 3.0. It measures whether the persistent-source population is stable, which matters more for TAAP than raw object count.

**[DATA]** At d_norm 3.0: 46,055 live objects; resolution classes {'COMPLEX': 31956, 'AMBIGUOUS': 8658, 'DISCRETE': 5441} (UNCALIBRATED until eps and X are measured); dispersed members 0.

**[DATA]** Spread of SOURCE objects (weighted RMS distance of members from centroid, in footprint widths):

| spread_norm | SOURCE objects |
|---|---|
| (0.0, 0.25] | 0 |
| (0.25, 0.5] | 38 |
| (0.5, 0.75] | 96 |
| (0.75, 1.0] | 61 |
| (1.0, 1.5] | 78 |
| (1.5, 2.0] | 30 |
| (2.0, 3.0] | 0 |
| (3.0, inf] | 0 |

