# Phase 4 — observation ledger note

> **Superseding design, pre-registered 2026-09-28:** [`prereg_phase4_opportunity.md`](prereg_phase4_opportunity.md) (SHA-256 in `prereg_phase4_opportunity.sha256`).
> The MEDIUM tier described below measures regional detection activity, not observation opportunity. Opportunity is split into **orbital** (answerable for VIIRS from the 16-day repeat; built as arm P, `phase4b_pass_schedule.md`) and **atmospheric** (not answerable: no cloud data). Regional activity becomes a qualifier of PASS_NO_DETECTION.
> Claim, narrowed: *"We know when no satellite passed. When one passed and nothing was detected across the region, we flag that as ambiguous between cloud and a genuine regional stand-down, and say so rather than guessing."* Everything below documents the MEDIUM-tier ledger, which Experiment A reports only as the arm labelled **circular**.

Run 2026-09-29 17:22 UTC. 303 SOURCE objects (d_norm 3.0, as of 2026-08-30); 991,360 daily rows; ledger backfilled from each object's first detection. Opportunity tier: MEDIUM (pass had a detection within 150 km).

Epistemic labels: **[DATA]** measured · **[INFERENCE]** interpretation.

## Expected slots (measured, not assumed)

**[DATA]** Dry-season (12, 01, 02, 03, 04) mean observed passes per object-day, by satellite: {'AQUA': 1.22, 'NOAA20': 2.41, 'NOAA21': 2.39, 'SNPP': 2.42, 'TERRA': 1.23}; rounded to {'AQUA': 1, 'NOAA20': 2, 'NOAA21': 2, 'SNPP': 2, 'TERRA': 1}.

## 1. Coverage is coupled to season (and so to detection activity)

**[DATA]** Share of expected slots observed, by month:

| month | AQUA | NOAA20 | NOAA21 | SNPP | TERRA |
|---|---|---|---|---|---|
| 2024-09 | 0.338 | 0.531 | 0.531 | 0.519 | 0.396 |
| 2024-10 | 0.624 | 0.851 | 0.832 | 0.832 | 0.739 |
| 2024-11 | 0.731 | 0.964 | 0.974 | 0.877 | 0.829 |
| 2024-12 | 0.775 | 0.949 | 0.938 | 0.913 | 0.825 |
| 2025-01 | 0.899 | 0.993 | 0.985 | 0.993 | 0.814 |
| 2025-02 | 0.925 | 0.982 | 0.996 | 0.997 | 0.88 |
| 2025-03 | 0.919 | 0.995 | 0.983 | 0.997 | 0.869 |
| 2025-04 | 0.676 | 0.972 | 0.955 | 0.968 | 0.662 |
| 2025-05 | 0.512 | 0.805 | 0.849 | 0.813 | 0.565 |
| 2025-06 | 0.362 | 0.573 | 0.562 | 0.574 | 0.368 |
| 2025-07 | 0.102 | 0.231 | 0.19 | 0.189 | 0.106 |
| 2025-08 | 0.215 | 0.417 | 0.488 | 0.482 | 0.18 |
| 2025-09 | 0.279 | 0.585 | 0.502 | 0.525 | 0.387 |
| 2025-10 | 0.477 | 0.757 | 0.741 | 0.724 | 0.559 |
| 2025-11 | 0.769 | 0.975 | 0.972 | 0.946 | 0.833 |
| 2025-12 | 0.896 | 0.99 | 0.995 | 0.987 | 0.846 |
| 2026-01 | 0.881 | 0.997 | 0.971 | 0.997 | 0.783 |
| 2026-02 | 0.927 | 0.999 | 0.998 | 0.998 | 0.906 |
| 2026-03 | 0.855 | 0.981 | 0.965 | 0.871 | 0.831 |
| 2026-04 | 0.745 | 0.994 | 0.994 | 0.926 | 0.815 |
| 2026-05 | 0.696 | 0.944 | 0.971 | 0 | 0.726 |
| 2026-06 | 0.544 | 0.835 | 0.862 | 0.76 | 0.55 |
| 2026-07 | 0.096 | 0.204 | 0.231 | 0.176 | 0.092 |
| 2026-08 | 0.162 | 0.275 | 0.25 | 0.239 | 0.067 |

**[INFERENCE]** Orbits do not change with the season, so a working satellite's true opportunity is roughly constant. Monsoon dips in the working satellites' columns are the MEDIUM tier reading *no detections within 150 km* as *could not see*. That behaves like a crude cloud proxy (a cloudy region yields no detections), which suppresses false alarms, but it also cannot see a regional shutdown (all sources within the radius stop -> NOT_OBSERVED -> UNCERTAIN, never CHANGED). Experiment A strata defined by this coverage are partly strata of detection activity. See decision point in the session report.

## 2. The SNPP outage: partial loss, measured

**[DATA]** Outage window 2026-04-28..2026-06-02:

| satellite | n_detected | n_no_detection | n_unobserved | coverage |
|---|---|---|---|---|
| AQUA | 118 | 8179 | 3619 | 0.696 |
| NOAA20 | 2398 | 21305 | 1263 | 0.949 |
| NOAA21 | 2355 | 22624 | 704 | 0.973 |
| SNPP | 23 | 280 | 21513 | 0.014 |
| TERRA | 195 | 8426 | 3244 | 0.727 |

**[DATA]** Same window one year earlier (2025-04-28..2025-06-02), SNPP working:

| satellite | n_detected | n_no_detection | n_unobserved | coverage |
|---|---|---|---|---|
| AQUA | 98 | 5866 | 5103 | 0.539 |
| NOAA20 | 1607 | 16971 | 3829 | 0.829 |
| NOAA21 | 1570 | 18448 | 3215 | 0.862 |
| SNPP | 1494 | 17751 | 3763 | 0.836 |
| TERRA | 131 | 6273 | 4597 | 0.582 |

**[DATA]** Per-object coverage (all satellites): outage median 0.703 (objects with zero coverage: 0 of 303); a year earlier median 0.827. Posterior theta_mean, median over objects: outage 0.019, a year earlier 0.014.

**[INFERENCE]** The SNPP outage removes one satellite's slots entirely (NOT_OBSERVED), while the others keep observing: reduced but non-zero coverage. The 2025 window is the same-season control for Experiment A; comparing April vs May 2026 would mix the outage with the dry-season wind-down.

## 3. Corroboration conditioned on opportunity (parked from Phase 2)

For SOURCE objects: when satellite A detects the object, and another satellite B had an opportunity at the same object at a given lag, how often did B detect it?

| lag | opportunities | detected | P(B detects | B could see) |
|---|---|---|---|
| <= 60 min | 271192 | 156372 | 0.577 |
| 6-18 h | 899023 | 184292 | 0.205 |
| ~24 h | 505939 | 275316 | 0.544 |

**[INFERENCE]** If the <= 60 min rate is close to the 6-18 h and ~24 h rates, cross-satellite 'corroboration' at 60 min is mostly persistence (the source is simply still there) rather than independent confirmation of a specific detection. SOURCE objects are persistent by selection, so this is the population where the two are hardest to separate. The opportunity itself is MEDIUM-tier and inherits the coupling in section 1.

## Gate 4

Three-band timeline for SOURCE object 1: `docs/figures/ledger_timeline.png`.

## 4. It is the monsoon, not the SP->NRT switch

**[DATA]** VIIRS coverage in July 2025 (SP) is 0.19-0.23; in July 2026 (NRT) it is 0.18-0.23. The collapse in coverage after 2026-07-01 in the timeline has the same size as the one a year earlier on the standard product. For working VIIRS satellites, MEDIUM-tier coverage goes from 0.98-0.997 (Jan-Mar 2025) to 0.19-0.23 (Jul 2025). Their orbits did not change.

## 5. An activity-independent pass schedule is feasible for VIIRS

**[DATA]** 89% of NOAA-20 / NOAA-21 passes (84% for SNPP) recur exactly one 16-day cycle later, within 2 min (median offset 0.0-0.5 min). **[INFERENCE]** Most of the rest are real passes that left no detection. So a geometric pass schedule can be built from the dry-season passes alone, with no TLEs, and it does not depend on detection activity. **[DATA]** Aqua and Terra show no 16-day repeat (median offset 50-62 min), consistent with drifting orbits, so the schedule approach does not extend to MODIS. Built as arm P: see `phase4b_pass_schedule.md`.

## Queued

- Opportunity-conditioned corroboration for EVENT objects (transients), where persistence and confirmation can differ; here, SOURCE objects only.
- IST-vs-UTC day boundary: the outage window in IST dates includes one SNPP pass at each edge (23 detections), because passes near 20:00 UTC fall on the next IST date.
