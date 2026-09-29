# TAAP audit note — odisha

Generated 2026-09-28 11:37 UTC. bbox [81.3, 17.8, 87.5, 22.6] · requested 2024-09-01 .. 2026-08-31.

Epistemic labels: **[DATA]** measured from this pull · **[PLAN]** threshold taken from the execution plan, not validated · **[INFERENCE]** interpretation, not measured.

## 0. What was ingested

**[DATA]** Raw chunks by source (from data/MANIFEST.csv):

| source | version_class | files | rows | empty | first | last |
|---|---|---|---|---|---|---|
| MODIS_NRT | NRT | 13 | 96 | 0 | 2026-07-01 | 2026-08-30 |
| MODIS_SP | SP | 134 | 24677 | 2 | 2024-09-01 | 2026-06-28 |
| VIIRS_NOAA20_NRT | NRT | 13 | 593 | 1 | 2026-07-01 | 2026-08-30 |
| VIIRS_NOAA20_SP | SP | 134 | 244989 | 0 | 2024-09-01 | 2026-06-28 |
| VIIRS_NOAA21_NRT | NRT | 146 | 233847 | 0 | 2024-09-01 | 2026-08-27 |
| VIIRS_SNPP_NRT | NRT | 13 | 561 | 2 | 2026-07-01 | 2026-08-30 |
| VIIRS_SNPP_SP | SP | 134 | 224308 | 7 | 2024-09-01 | 2026-06-28 |

**[DATA]** Valid detections after normalisation: **729,070**; quarantined rows: **1**; span 728 days.

Quarantine reasons:

| reason | n |
|---|---|
| outside_bbox; | 1 |

**[DATA]** Fields nulled (row kept):

_(no rows)_

**[DATA]** Detections per satellite per month — a column dropping to zero is a sensor outage the observation ledger must know about:

| month | AQUA | NOAA20 | NOAA21 | SNPP | TERRA |
|---|---|---|---|---|---|
| 2024-09 | 64 | 1335 | 1345 | 1267 | 91 |
| 2024-10 | 170 | 2931 | 2836 | 2743 | 239 |
| 2024-11 | 235 | 5210 | 4956 | 4656 | 293 |
| 2024-12 | 1282 | 12639 | 11701 | 11896 | 406 |
| 2025-01 | 1383 | 13810 | 13063 | 13159 | 332 |
| 2025-02 | 1296 | 13135 | 13703 | 13563 | 396 |
| 2025-03 | 2925 | 40885 | 36308 | 41978 | 628 |
| 2025-04 | 745 | 10914 | 10986 | 11253 | 192 |
| 2025-05 | 204 | 3518 | 3550 | 3709 | 161 |
| 2025-06 | 95 | 2128 | 2282 | 1961 | 114 |
| 2025-07 | 22 | 295 | 384 | 322 | 29 |
| 2025-08 | 38 | 924 | 941 | 876 | 56 |
| 2025-09 | 71 | 1375 | 1471 | 1396 | 98 |
| 2025-10 | 126 | 2886 | 2856 | 2740 | 199 |
| 2025-11 | 296 | 6926 | 6422 | 6395 | 348 |
| 2025-12 | 2022 | 21624 | 20470 | 20657 | 418 |
| 2026-01 | 1761 | 16111 | 15216 | 15815 | 362 |
| 2026-02 | 1589 | 18899 | 16914 | 18300 | 467 |
| 2026-03 | 2354 | 35120 | 35768 | 28387 | 501 |
| 2026-04 | 1155 | 22480 | 20844 | 19970 | 427 |
| 2026-05 | 387 | 7827 | 7180 | 0 | 307 |
| 2026-06 | 165 | 4017 | 4024 | 3264 | 228 |
| 2026-07 | 21 | 254 | 297 | 231 | 25 |
| 2026-08 | 29 | 339 | 330 | 330 | 21 |

## Q1 — Is the `type` column usable?

**[DATA]** Fraction of rows with `type` populated:

| sensor_family | version_class | frac_type_populated |
|---|---|---|
| MODIS | NRT | 0 |
| MODIS | SP | 1 |
| VIIRS | NRT | 0 |
| VIIRS | SP | 1 |

**[DATA]** MODIS monthly share by type (typed rows only):

| month | type_0 | type_2 | type_3 | rows |
|---|---|---|---|---|
| 2024-09 | 0.2968 | 0.7032 | 0 | 155 |
| 2024-10 | 0.4108 | 0.5892 | 0 | 409 |
| 2024-11 | 0.4773 | 0.5227 | 0 | 528 |
| 2024-12 | 0.8294 | 0.1706 | 0 | 1688 |
| 2025-01 | 0.7726 | 0.2274 | 0 | 1715 |
| 2025-02 | 0.7778 | 0.2222 | 0 | 1692 |
| 2025-03 | 0.9097 | 0.09035 | 0 | 3553 |
| 2025-04 | 0.8388 | 0.1612 | 0 | 937 |
| 2025-05 | 0.4959 | 0.5041 | 0 | 365 |
| 2025-06 | 0.4737 | 0.5263 | 0 | 209 |
| 2025-07 | 0.2353 | 0.7647 | 0 | 51 |
| 2025-08 | 0.1489 | 0.8511 | 0 | 94 |
| 2025-09 | 0.1953 | 0.8047 | 0 | 169 |
| 2025-10 | 0.1354 | 0.8646 | 0 | 325 |
| 2025-11 | 0.3012 | 0.6988 | 0 | 644 |
| 2025-12 | 0.7881 | 0.2119 | 0 | 2440 |
| 2026-01 | 0.7683 | 0.2317 | 0 | 2123 |
| 2026-02 | 0.7777 | 0.2223 | 0 | 2056 |
| 2026-03 | 0.8571 | 0.1429 | 0 | 2855 |
| 2026-04 | 0.8034 | 0.196 | 0.0006321 | 1582 |
| 2026-05 | 0.6095 | 0.3905 | 0 | 694 |
| 2026-06 | 0.486 | 0.514 | 0 | 393 |

**[DATA]** VIIRS monthly share by type (typed rows only):

| month | type_0 | type_2 | type_3 | rows |
|---|---|---|---|---|
| 2024-09 | 0.09646 | 0.887 | 0.01653 | 2602 |
| 2024-10 | 0.1151 | 0.871 | 0.01392 | 5674 |
| 2024-11 | 0.3178 | 0.6731 | 0.009122 | 9866 |
| 2024-12 | 0.7067 | 0.2894 | 0.003913 | 24535 |
| 2025-01 | 0.6629 | 0.3334 | 0.003708 | 26969 |
| 2025-02 | 0.7035 | 0.2928 | 0.003783 | 26698 |
| 2025-03 | 0.9006 | 0.09803 | 0.0014 | 82863 |
| 2025-04 | 0.7535 | 0.2432 | 0.003293 | 22167 |
| 2025-05 | 0.4979 | 0.4973 | 0.004843 | 7227 |
| 2025-06 | 0.4762 | 0.517 | 0.006848 | 4089 |
| 2025-07 | 0.1491 | 0.8444 | 0.006483 | 617 |
| 2025-08 | 0.09833 | 0.8917 | 0.01 | 1800 |
| 2025-09 | 0.1093 | 0.8834 | 0.007218 | 2771 |
| 2025-10 | 0.1404 | 0.8509 | 0.00871 | 5626 |
| 2025-11 | 0.3241 | 0.6686 | 0.007207 | 13321 |
| 2025-12 | 0.7442 | 0.253 | 0.002815 | 42281 |
| 2026-01 | 0.6633 | 0.3333 | 0.003383 | 31926 |
| 2026-02 | 0.741 | 0.2564 | 0.002608 | 37199 |
| 2026-03 | 0.8745 | 0.124 | 0.001496 | 63507 |
| 2026-04 | 0.8379 | 0.16 | 0.00212 | 42450 |
| 2026-05 | 0.6069 | 0.389 | 0.004088 | 7827 |
| 2026-06 | 0.51 | 0.4872 | 0.002884 | 7281 |

**[DATA]** MODIS same-calendar-month share, one year apart (SP rows only; months with >= 50 typed rows):

| type | earlier | later | share_earlier | share_later | ratio | step |
|---|---|---|---|---|---|---|
| 0 | 2024-09 | 2025-09 | 0.2968 | 0.1953 | 1.52 | False |
| 2 | 2024-09 | 2025-09 | 0.7032 | 0.8047 | 1.144 | False |
| 0 | 2024-10 | 2025-10 | 0.4108 | 0.1354 | 3.034 | True |
| 2 | 2024-10 | 2025-10 | 0.5892 | 0.8646 | 1.467 | False |
| 0 | 2024-11 | 2025-11 | 0.4773 | 0.3012 | 1.584 | False |
| 2 | 2024-11 | 2025-11 | 0.5227 | 0.6988 | 1.337 | False |
| 0 | 2024-12 | 2025-12 | 0.8294 | 0.7881 | 1.052 | False |
| 2 | 2024-12 | 2025-12 | 0.1706 | 0.2119 | 1.242 | False |
| 0 | 2025-01 | 2026-01 | 0.7726 | 0.7683 | 1.006 | False |
| 2 | 2025-01 | 2026-01 | 0.2274 | 0.2317 | 1.019 | False |
| 0 | 2025-02 | 2026-02 | 0.7778 | 0.7777 | 1 | False |
| 2 | 2025-02 | 2026-02 | 0.2222 | 0.2223 | 1 | False |
| 0 | 2025-03 | 2026-03 | 0.9097 | 0.8571 | 1.061 | False |
| 2 | 2025-03 | 2026-03 | 0.09035 | 0.1429 | 1.582 | False |
| 0 | 2025-04 | 2026-04 | 0.8388 | 0.8034 | 1.044 | False |
| 2 | 2025-04 | 2026-04 | 0.1612 | 0.196 | 1.216 | False |
| 0 | 2025-05 | 2026-05 | 0.4959 | 0.6095 | 1.229 | False |
| 2 | 2025-05 | 2026-05 | 0.5041 | 0.3905 | 1.291 | False |
| 0 | 2025-06 | 2026-06 | 0.4737 | 0.486 | 1.026 | False |
| 2 | 2025-06 | 2026-06 | 0.5263 | 0.514 | 1.024 | False |

**[DATA]** VIIRS same-calendar-month share, one year apart (SP rows only; months with >= 50 typed rows):

| type | earlier | later | share_earlier | share_later | ratio | step |
|---|---|---|---|---|---|---|
| 0 | 2024-09 | 2025-09 | 0.09646 | 0.1093 | 1.134 | False |
| 2 | 2024-09 | 2025-09 | 0.887 | 0.8834 | 1.004 | False |
| 0 | 2024-10 | 2025-10 | 0.1151 | 0.1404 | 1.22 | False |
| 2 | 2024-10 | 2025-10 | 0.871 | 0.8509 | 1.024 | False |
| 0 | 2024-11 | 2025-11 | 0.3178 | 0.3241 | 1.02 | False |
| 2 | 2024-11 | 2025-11 | 0.6731 | 0.6686 | 1.007 | False |
| 0 | 2024-12 | 2025-12 | 0.7067 | 0.7442 | 1.053 | False |
| 2 | 2024-12 | 2025-12 | 0.2894 | 0.253 | 1.144 | False |
| 0 | 2025-01 | 2026-01 | 0.6629 | 0.6633 | 1.001 | False |
| 2 | 2025-01 | 2026-01 | 0.3334 | 0.3333 | 1 | False |
| 0 | 2025-02 | 2026-02 | 0.7035 | 0.741 | 1.053 | False |
| 2 | 2025-02 | 2026-02 | 0.2928 | 0.2564 | 1.142 | False |
| 0 | 2025-03 | 2026-03 | 0.9006 | 0.8745 | 1.03 | False |
| 2 | 2025-03 | 2026-03 | 0.09803 | 0.124 | 1.265 | False |
| 0 | 2025-04 | 2026-04 | 0.7535 | 0.8379 | 1.112 | False |
| 2 | 2025-04 | 2026-04 | 0.2432 | 0.16 | 1.52 | False |
| 0 | 2025-05 | 2026-05 | 0.4979 | 0.6069 | 1.219 | False |
| 2 | 2025-05 | 2026-05 | 0.4973 | 0.389 | 1.278 | False |
| 0 | 2025-06 | 2026-06 | 0.4762 | 0.51 | 1.071 | False |
| 2 | 2025-06 | 2026-06 | 0.517 | 0.4872 | 1.061 | False |

**[DATA]** Step test per series. A share counts as a step if it moves > 2.0x AND by > 0.005 between the same calendar month in consecutive years **[PLAN thresholds]**. The first version scanned along the calendar and flagged the monsoon-to-dry-season transition as a step; that detector measured seasonality, not labelling, and was replaced after seeing this data (thresholds unchanged).

| index | step | month_pairs | max_ratio | max_abs_diff |
|---|---|---|---|---|
| MODIS type=0 | True | 10 | 3.034 | 0.2754 |
| MODIS type=2 | False | 10 | 1.582 | 0.2754 |
| VIIRS type=0 | False | 10 | 1.22 | 0.109 |
| VIIRS type=2 | False | 10 | 1.52 | 0.1083 |

**DECISION:** DROP the type-based labelling function; retain the column for audit only. `type` is absent from NRT rows, so the function would label SP rows and abstain on the rest, and that coverage correlates with satellite (all of NOAA-21) and period (the recent tail). Separately, a same-month step was flagged in MODIS type=0.

## Q2 — Does ΔBT45 separate anything? (VIIRS only)

**[DATA]** VIIRS detections with both BTs: 704,297. Foldover-suspected fraction: **0.00001** (keep threshold 0.0005 **[PLAN]**).

| saturation_state | n |
|---|---|
| NOMINAL | 692778 |
| SATURATED | 11394 |
| ANOMALOUS | 117 |
| FOLDOVER_SUSPECTED | 8 |

ΔBT (I4 − I5) histogram, K:

| bt_diff | n |
|---|---|
| (-60, -50] | 1 |
| (-50, -40] | 0 |
| (-40, -30] | 2 |
| (-30, -20] | 6 |
| (-20, -10] | 24 |
| (-10, 0] | 74 |
| (0, 10] | 143 |
| (10, 20] | 185428 |
| (20, 30] | 221996 |
| (30, 40] | 225626 |
| (40, 50] | 52809 |
| (50, 60] | 11188 |
| (60, 70] | 6234 |
| (70, 80] | 726 |
| (80, 90] | 15 |
| (90, 100] | 0 |

24 rows below −60 K.

MODIS rows are excluded: the foldover rule describes VIIRS I-band behaviour.

**DECISION:** DELETE `saturation_state` now (foldover fraction 0.00001 <= 0.0005): the foldover branch it exists for is too rare to separate anything. Do not build schema/tests/features for it. (Whether plain saturation is worth keeping is Q3's question.)

## Q3 — Do saturated detections carry high confidence? (VIIRS only)

**[DATA]** Confidence class distribution by saturation state (rows sum to 1):

| saturation_state | conf_h | conf_l | conf_n | rows |
|---|---|---|---|---|
| NOMINAL | 0 | 0.1627 | 0.8373 | 692778 |
| SATURATED | 0.9672 | 0.03282 | 0 | 11394 |

**DECISION:** THRESHOLD CONSISTENT BUT REDUNDANT: VIIRS `high` confidence IS the saturation class by definition (FIRMS FAQ: 'High confidence fire pixels are associated with day or nighttime saturated pixels'). The 360 K threshold approximates NASA's own saturation test (P(high|sat)=0.967 vs P(high|nominal)=0.000; P(low|sat)=0.033 vs 0.163; P(sat|high)=1.000.) A separate saturation feature would duplicate `confidence_class`; use that.

## Q4 — Is there an NRT / standard-product boundary?

**[DATA]** Date range per satellite and processing path:

| satellite | version_class | min | max | size |
|---|---|---|---|---|
| AQUA | NRT | 2026-07-01 | 2026-08-28 | 50 |
| AQUA | SP | 2024-09-02 | 2026-06-28 | 18385 |
| NOAA20 | NRT | 2026-07-01 | 2026-08-29 | 593 |
| NOAA20 | SP | 2024-09-01 | 2026-06-30 | 244989 |
| NOAA21 | NRT | 2024-09-01 | 2026-08-29 | 233847 |
| SNPP | NRT | 2026-07-01 | 2026-08-29 | 561 |
| SNPP | SP | 2024-09-01 | 2026-06-30 | 224307 |
| TERRA | NRT | 2026-07-07 | 2026-08-30 | 46 |
| TERRA | SP | 2024-09-01 | 2026-06-29 | 6292 |

**[DATA]** Version strings:

| sensor_family | version_class | version_strings |
|---|---|---|
| MODIS | NRT | 6.1NRT |
| MODIS | SP | 61.03 |
| VIIRS | NRT | 2.0NRT |
| VIIRS | SP | 2 |

### Same-month comparison, NOAA-21 as control

SP and NRT never overlap in time, so a direct SP-vs-NRT comparison is confounded with season. Each NRT month is compared with the same calendar month one year earlier (SP). NOAA-21 is NRT in both years and estimates genuine year-to-year change. `path_ratio` = (sat now / sat a year ago) ÷ (NOAA-21 now / NOAA-21 a year ago); 1 = no processing-path effect on volume.

**What the tests can and cannot show.** The unit test plants a known effect and recovers it, which proves the *estimator is implemented correctly*. It says nothing about the *identifying assumption*: that, absent the switch, the treated satellites and NOAA-21 would have moved alike year over year (parallel trends). NOAA-21 is the one satellite with no standard product, a sign its product is less mature, so its own drift is a real threat. The placebo below probes that assumption; it cannot prove it.

**[DATA] Placebo, parallel-trends test** — month pairs a year apart with NO path change (treated SP both years, NOAA-21 NRT both years), months 09, 10, 11, 12. Expected ≈ 1. Pass band [0.8, 1.25] **[PLAN — fixed before seeing data]**:

| group | n_earlier | n_later | path_ratio | ci_lo | ci_hi |
|---|---|---|---|---|---|
| AQUA | 1751 | 2515 | 0.9587 | 0.8998 | 1.022 |
| NOAA20 | 22115 | 32811 | 0.9903 | 0.9664 | 1.015 |
| SNPP | 20562 | 31188 | 1.012 | 0.9876 | 1.038 |
| TERRA | 1029 | 1063 | 0.6895 | 0.6318 | 0.7526 |
| VIIRS_TREATED | 42677 | 63999 | 1.001 | 0.9837 | 1.019 |
| ALL_TREATED | 45457 | 67577 | 0.9923 | 0.9777 | 1.007 |

**[DATA] Empirical null** — per-month placebo ratios over *every* eligible no-change month. This is how far the design moves with no treatment:

| sat | n_months | null_min | null_median | null_max |
|---|---|---|---|---|
| AQUA | 9 | 0.736 | 0.972 | 1.093 |
| NOAA20 | 9 | 0.872 | 1.002 | 1.166 |
| SNPP | 9 | 0.6864 | 0.9926 | 1.093 |
| TERRA | 9 | 0.5885 | 0.9361 | 1.172 |

**[DATA] Main estimate** — the SP→NRT switch, per satellite, VIIRS-only and all treated pooled:

| group | n_earlier | n_later | path_ratio | ci_lo | ci_hi |
|---|---|---|---|---|---|
| AQUA | 60 | 50 | 1.761 | 1.196 | 2.594 |
| NOAA20 | 1219 | 593 | 1.028 | 0.8968 | 1.178 |
| SNPP | 1198 | 561 | 0.9896 | 0.8619 | 1.136 |
| TERRA | 85 | 46 | 1.144 | 0.7891 | 1.658 |
| VIIRS_TREATED | 2417 | 1154 | 1.009 | 0.9156 | 1.112 |
| ALL_TREATED | 2562 | 1250 | 1.031 | 0.9493 | 1.12 |

Per month:

| later | earlier | sat | n_earlier | n_later | n21_earlier | n21_later | path_ratio | ci_lo | ci_hi |
|---|---|---|---|---|---|---|---|---|---|
| 2026-07 | 2025-07 | AQUA | 22 | 21 | 384 | 297 | 1.234 | 0.666 | 2.287 |
| 2026-07 | 2025-07 | NOAA20 | 295 | 254 | 384 | 297 | 1.113 | 0.888 | 1.396 |
| 2026-07 | 2025-07 | SNPP | 322 | 231 | 384 | 297 | 0.9275 | 0.7392 | 1.164 |
| 2026-07 | 2025-07 | TERRA | 29 | 25 | 384 | 297 | 1.115 | 0.6393 | 1.943 |
| 2026-08 | 2025-08 | AQUA | 38 | 29 | 941 | 330 | 2.176 | 1.321 | 3.585 |
| 2026-08 | 2025-08 | NOAA20 | 924 | 339 | 941 | 330 | 1.046 | 0.8767 | 1.248 |
| 2026-08 | 2025-08 | SNPP | 876 | 330 | 941 | 330 | 1.074 | 0.8989 | 1.284 |
| 2026-08 | 2025-08 | TERRA | 56 | 21 | 941 | 330 | 1.069 | 0.6377 | 1.793 |

`ci_lo`/`ci_hi` are log-Poisson intervals. They assume independent detections, but one fire yields many pixels, so they are **too narrow**. They are shown for reference; no verdict uses them. Verdicts use the placebo band and the empirical null.

**[DATA] Control stability** — NOAA-21 / NOAA-20 monthly count ratio (same instrument, same orbital plane). A trend here means the control was itself changing:

| month | NOAA21 | NOAA20 | n21_over_n20 |
|---|---|---|---|
| 2024-09 | 1345 | 1335 | 1.007 |
| 2024-10 | 2836 | 2931 | 0.9676 |
| 2024-11 | 4956 | 5210 | 0.9512 |
| 2024-12 | 11701 | 12639 | 0.9258 |
| 2025-01 | 13063 | 13810 | 0.9459 |
| 2025-02 | 13703 | 13135 | 1.043 |
| 2025-03 | 36308 | 40885 | 0.8881 |
| 2025-04 | 10986 | 10914 | 1.007 |
| 2025-05 | 3550 | 3518 | 1.009 |
| 2025-06 | 2282 | 2128 | 1.072 |
| 2025-07 | 384 | 295 | 1.302 |
| 2025-08 | 941 | 924 | 1.018 |
| 2025-09 | 1471 | 1375 | 1.07 |
| 2025-10 | 2856 | 2886 | 0.9896 |
| 2025-11 | 6422 | 6926 | 0.9272 |
| 2025-12 | 20470 | 21624 | 0.9466 |
| 2026-01 | 15216 | 16111 | 0.9444 |
| 2026-02 | 16914 | 18899 | 0.895 |
| 2026-03 | 35768 | 35120 | 1.018 |
| 2026-04 | 20844 | 22480 | 0.9272 |
| 2026-05 | 7180 | 7827 | 0.9173 |
| 2026-06 | 4024 | 4017 | 1.002 |
| 2026-07 | 297 | 254 | 1.169 |
| 2026-08 | 330 | 339 | 0.9735 |

**[DATA]** Per-detection properties in the compared months:

| satellite | month | path | n | median_frp | frac_conf_high | median_bt_mir | night_frac | median_footprint_km2 |
|---|---|---|---|---|---|---|---|---|
| AQUA | 2025-07 | SP | 22 | 8.25 | 0.1364 | 312.2 | 0.5455 | 1.32 |
| NOAA20 | 2025-07 | SP | 295 | 1.67 | 0 | 307.9 | 0.8203 | 0.2024 |
| NOAA21 | 2025-07 | NRT | 384 | 1.96 | 0.002604 | 308.6 | 0.8828 | 0.1755 |
| SNPP | 2025-07 | SP | 322 | 1.92 | 0.003106 | 309.1 | 0.8665 | 0.1848 |
| TERRA | 2025-07 | SP | 29 | 7.7 | 0.06897 | 312.2 | 0.4138 | 1.1 |
| AQUA | 2026-07 | NRT | 21 | 7.24 | 0.09524 | 307.9 | 0.5714 | 1.166 |
| NOAA20 | 2026-07 | NRT | 254 | 1.9 | 0.003937 | 307.1 | 0.9016 | 0.2024 |
| NOAA21 | 2026-07 | NRT | 297 | 2.04 | 0 | 307.4 | 0.8418 | 0.1794 |
| SNPP | 2026-07 | NRT | 231 | 1.77 | 0 | 307.8 | 0.9091 | 0.2052 |
| TERRA | 2026-07 | NRT | 25 | 6.13 | 0.04 | 308.6 | 0.44 | 1.102 |
| AQUA | 2025-08 | SP | 38 | 6.55 | 0.02632 | 306.6 | 0.6316 | 1.05 |
| NOAA20 | 2025-08 | SP | 924 | 1.77 | 0 | 307.9 | 0.9037 | 0.1716 |
| NOAA21 | 2025-08 | NRT | 941 | 1.96 | 0 | 307.1 | 0.8969 | 0.2052 |
| SNPP | 2025-08 | SP | 876 | 1.535 | 0 | 306.1 | 0.9361 | 0.2091 |
| TERRA | 2025-08 | SP | 56 | 6.45 | 0.03571 | 311.8 | 0.3571 | 1 |
| AQUA | 2026-08 | NRT | 29 | 7.19 | 0 | 307.6 | 0.6207 | 1.241 |
| NOAA20 | 2026-08 | NRT | 339 | 1.86 | 0 | 309.2 | 0.7965 | 0.1755 |
| NOAA21 | 2026-08 | NRT | 330 | 2.155 | 0 | 308.1 | 0.8727 | 0.1978 |
| SNPP | 2026-08 | NRT | 330 | 1.57 | 0.006061 | 306.5 | 0.9 | 0.2009 |
| TERRA | 2026-08 | NRT | 21 | 6.02 | 0.09524 | 310.6 | 0.4762 | 1.061 |

**[INFERENCE]** Residual limits: a satellite-specific change that coincides with the switch (orbit drift, degradation) is indistinguishable from a path effect. MODIS is a different instrument and orbit, so compare its row with the VIIRS rows before pooling.

**DECISION:** BOUNDARY PRESENT (excluding NOAA-21): record `version_class` on every detection, ablate it later, and never train across the boundary without an explicit check. PLACEBO (months 09,10,11,12, no path change), pre-registered all-groups rule: FAIL for TERRA x0.69. Per-group reading (rule added AFTER seeing this data): the control is shared, so a failure confined to TERRA implicates that group, not NOAA-21. Estimates are treated as identified only for groups whose placebo passed: ALL_TREATED, AQUA, NOAA20, SNPP, VIIRS_TREATED. Main estimate: AQUA x1.76 [identified; OUTSIDE placebo range 0.74-1.09]; NOAA20 x1.03 [identified; inside placebo range 0.87-1.17]; SNPP x0.99 [identified; inside placebo range 0.69-1.09]; TERRA x1.14 [NOT identified; inside placebo range 0.59-1.17]; VIIRS_TREATED x1.01 [identified]; ALL_TREATED x1.03 [identified].

## Q5 — Do quarterly volumes shift more than 2×?

**[DATA]** Raw counts are confounded by how many satellites were operating, so the decision uses detections per *satellite-day* (a satellite counts from its first to last detection in the pull). Quarters with < 45 days in the span are shown but excluded.

| quarter | n | days_in_span | sat_days | per_day | per_sat_day | night_frac |
|---|---|---|---|---|---|---|
| 2024Q3 | 4102 | 30 | 149 | 136.7 | 27.53 | 0.9015 |
| 2024Q4 | 62193 | 92 | 460 | 676 | 135.2 | 0.4749 |
| 2025Q1 | 206564 | 90 | 450 | 2295 | 459 | 0.3379 |
| 2025Q2 | 51812 | 91 | 455 | 569.4 | 113.9 | 0.3468 |
| 2025Q3 | 8298 | 92 | 460 | 90.2 | 18.04 | 0.8994 |
| 2025Q4 | 94385 | 92 | 460 | 1026 | 205.2 | 0.4241 |
| 2026Q1 | 207564 | 90 | 450 | 2306 | 461.3 | 0.3093 |
| 2026Q2 | 92275 | 91 | 455 | 1014 | 202.8 | 0.3269 |
| 2026Q3 | 1877 | 61 | 300 | 30.77 | 6.257 | 0.8498 |

**DECISION:** PER-SEASON CALIBRATION REQUIRED: max/min quarterly rate per satellite-day = 73.72x (> 2.0x).

## Extra checks

### Day/night flag vs IST clock

**[DATA]** FIRMS `daynight` agrees with IST 06:00–18:00 on **1.000** of rows. **[INFERENCE]** Near 1.0 means the UTC→IST conversion is right; the residue is dawn/dusk passes, since FIRMS uses solar zenith angle, not clock time.

| daynight | IST 06-18 | IST 18-06 |
|---|---|---|
| D | 464632 | 0 |
| N | 0 | 264438 |

### Corroboration window vs actual satellite spacing

**[DATA]** With radius 500 m / window 3600 s, **60.023%** of detections are corroborated by another satellite.

**[DATA]** Time gaps between detections from *different* satellites within 500 m and 10800 s of each other (random sample):

| pair | n | p10 | median | p90 | frac_within_window |
|---|---|---|---|---|---|
| NOAA20-SNPP | 14383 | 1200 | 1320 | 4680 | 0.8491 |
| NOAA21-SNPP | 13662 | 1440 | 1740 | 4260 | 0.8325 |
| NOAA20-NOAA21 | 12289 | 2880 | 3000 | 3180 | 1 |
| AQUA-NOAA20 | 577 | 2100 | 4740 | 7860 | 0.3033 |
| AQUA-SNPP | 550 | 1680 | 4680 | 7500 | 0.3218 |
| AQUA-NOAA21 | 474 | 1680 | 4620 | 7740 | 0.3165 |
| SNPP-TERRA | 17 | 9732 | 1.014e+04 | 1.073e+04 | 0 |
| NOAA21-TERRA | 14 | 8670 | 9660 | 1.08e+04 | 0 |
| NOAA20-TERRA | 7 | 9924 | 1.068e+04 | 1.068e+04 | 0 |

**FINDING [DATA]:** for SNPP-TERRA (median 169 min), NOAA21-TERRA (median 161 min), NOAA20-TERRA (median 178 min), even the 10th-percentile gap exceeds the 60-min window, so these pairs can never corroborate each other at the current setting.

**[DATA]** Corroboration-window sweep: share of detections with a neighbour within 500 m from a different satellite, and from the same satellite as a reference:

| window_min | cross_satellite | same_satellite |
|---|---|---|
| 15 | 0.002265 | 0.4222 |
| 30 | 0.4463 | 0.4222 |
| 45 | 0.486 | 0.4222 |
| 60 | 0.6002 | 0.4222 |
| 90 | 0.6163 | 0.4222 |
| 120 | 0.6188 | 0.4376 |
| 180 | 0.6201 | 0.4376 |

**[INFERENCE]** A plateau after ~60 min is expected whatever the sources do: the VIIRS constellation passes within ~50 min, and no satellite passes again until the next overpass cluster. So the plateau reflects the observing schedule. It cannot by itself show that corroboration is independent confirmation rather than recurrence. The discriminating test needs the Phase-4 ledger: count confirmation only when the second satellite could have seen the spot. The same-satellite rate at 15 min is neighbouring pixels of one fire in one overpass, not recurrence.

**[INFERENCE]** If a satellite pair's median gap is well above the window, the plan's 'seen twice within minutes' premise does not hold for that pair and the window should be revisited before Phase 3 relies on corroboration.

## GATE

**GATE: PASS** — 729,070 valid detections over 728 days.

Decisions to record before Phase 3: the five **DECISION** lines above.
