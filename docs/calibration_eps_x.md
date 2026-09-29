# Positional-noise calibration (eps, X)

Rules: `prereg_phase4_opportunity.md` §5 and Addendum 1, fixed before this run.

**[DATA]** GIHS centroids in bbox: 184; WRI combustion plants: 32; SOURCE objects with >= 20 VIIRS detections: 302. One-to-one isolated matches: **GIHS 32**, WRI 0.

**[DATA]** Estimates (normalised residual = distance from the object's weighted centroid / sqrt(own footprint)):

| index | objects | viirs_detections | eps_p90_resid | resid_p50 | X_p95_spread_norm | spread_norm_p50 | X_variant_viirs_only_p95 |
|---|---|---|---|---|---|---|---|
| GIHS (primary) | 32 | 2.128e+04 | 1.029 | 0.5057 | 1.05 | 0.5178 | 1.048 |

**[DATA]** What each estimate implies at d_norm 3.0:

| estimate | eps | X | % detections ambiguous (d2-d1 < 2 eps) | % live objects spread > X | % SOURCE spread > X |
|---|---|---|---|---|---|
| GIHS (primary) | 1.029 | 1.05 | 46.09 | 69.39 | 33 |

**Pre-registered floor check:** eps from pixel-centre reporting alone is ~0.38 mean / 0.71 max footprint widths.

**Outcome:** GIHS has >= 20 reference objects, so eps and X are set from the GIHS row.

**Scope:** these describe strong persistent sources, the population GIHS finds. The direction of any bias relative to a typical object is unknown; no bound is claimed. GIHS is used here to measure sensor noise, and later as a weak-label source: reuse of a source, not of labels.

## Reading the result

**[DATA] eps = 1.03 footprint widths (p90), median residual 0.51.** This is close to the original "about one footprint width" estimate. The later suggestion that this was too generous is **not supported**. The median is above the ~0.38 expected from pixel-centre reporting alone, so geolocation error and source extent add to it.

**[INFERENCE] Known-direction bias: truncation.** A detection can only be attached to an object if its d_norm is < 3 (p99 of attached d_norm is 2.87). Residuals beyond the association radius are never observed, so **eps is biased low by truncation**. This is separate from the unknown-direction population bias (GIHS finds strong persistent sources).

**[DATA] Consequence for ambiguity.** 2·eps = 2.06, against an association threshold of 3.0: the association radius is only about 1.5× the noise band. 46% of detections have a best/second-best choice inside positional noise. That is a real property of the sensor at this geometry, not flag noise. It fits Experiment 0: merging into fake persistent sources starts just above 3.0.

**[DATA] Resolution under the measured eps and X (d_norm 3.0):**

| state | DISCRETE | COMPLEX | AMBIGUOUS |
|---|---|---|---|
| SOURCE (303) | 85 | 100 | 118 |
| EVENT | 2,232 | 23,645 | 4,711 |
| PROVISIONAL | 3,124 | 8,211 | 3,829 |

**Only 85 of 303 persistent sources (28%) are eligible for facility-level attribution** (retrospective rule R1).

**[INFERENCE] COMPLEX means different things for different states.** For SOURCE objects, spread above X means co-located sources were merged. For EVENT objects it mostly means the fire moved. Attribution only concerns SOURCE objects, so resolution classes should be read, and reported, for SOURCE only.

**[DATA] `ambiguous_frac` = 0.2 is now load-bearing.** It is an unvalidated choice. SOURCE objects' share of ambiguous attachments has a median of 0.41 (IQR 0.14–0.63), so this single choice decides most of the AMBIGUOUS count.

**[DATA] WRI secondary estimate: none.** 0 of 31 coal plants matched one-to-one. The median distance from a WRI coal plant to the nearest SOURCE object is **6.3 km**; only 1 plant has a SOURCE within 1 km. **[INFERENCE]** Either coal power plants mostly do not register as persistent VIIRS thermal sources, or WRI coordinates are coarse. We cannot tell which. Either way, the plan's labelling function "within 1 km of a WRI plant → INDUSTRIAL" (§8.1) would label almost nothing: flagged for Phase 8.
