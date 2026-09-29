# Experiment A — protocol (LOCKED 2026-09-29)

**Status:** approved as drafted by the project owner on 2026-09-29 and locked before any arm produced a CHANGED verdict. The SHA-256 of everything above the addenda marker is in `protocol_exp_a.sha256`; `tests/test_preregistration.py` fails if it changes.

Question: **does modelling observation opportunity prevent false CHANGED alerts, without losing the ability to detect real change?**

## 1. Units and data

- **Units:** the 303 SOURCE objects (d_norm 3.0, as of 2026-08-30). Monitoring covers all SOURCE objects; attribution classes (DISCRETE/COMPLEX/AMBIGUOUS) are irrelevant here.
- **Ledgers:** arm P = `observation_daily_armP.parquet`; arm M = `observation_daily.parquet`; arm C = raw detection counts.

## 2. Arms and the CHANGED rule (the same effect size for all three)

**Windows:** the *current* window is the last 30 days; the *baseline* is the 90 days before it.

| Arm | Activity measure | CHANGED | UNCERTAIN |
|---|---|---|---|
| **P** (primary) | θ from PASS_DETECTED vs all PASS_NO_DETECTION; NO_PASS excluded | P(θ_current < 0.5 · θ_baseline) ≥ 0.95, by Monte Carlo over both Beta posteriors | current-window arm-P coverage < 0.5 |
| **M** (labelled circular) | θ from the MEDIUM ledger | same rule | current-window MEDIUM coverage < 0.5 |
| **C** (control) | detections per day | current mean < 0.5 × baseline mean, and baseline ≥ 5 detections | never (a count system has no notion of it) |

- Otherwise the verdict is STABLE.
- Every arm-P CHANGED is annotated with the share of its current-window no-detection passes that were REGIONAL_QUIET (prereg §3: annotate, never suppress).
- Values marked **[PROPOSED]** need your approval: 30/90 days, the 0.5 effect size, 0.95, coverage 0.5, baseline ≥ 5.

## 3. Primary test — the SNPP outage (real data, no injection)

**Counterfactual design.** For each object and each arm, compute two verdicts at the window ending 2026-06-02:

- **(a) actual:** all satellites, as observed. SNPP is present in the baseline and absent in the current window.
- **(b) reference:** the same arm with SNPP removed from both baseline and current, i.e. a system that never had SNPP.

**Outcomes:**

- **Outage-attributable false alarm:** CHANGED in (a) but not in (b). This needs no ground truth about whether the sources really changed: any verdict that differs is caused by the coverage loss alone.
- **Same-season check:** the same (a) vs (b) comparison at the window ending 2025-06-02, when SNPP was working. Expected difference ≈ 0 for every arm.

Reported per arm, with a bootstrap 95% CI over objects.

## 4. Supplement — injections (labelled synthetic in every table)

| Injection | What changes | Correct response |
|---|---|---|
| **I1 coverage loss** | remove ALL of one VIIRS satellite's passes for 14 days (NO_PASS in P; unobserved in M; its detections vanish in C) | no CHANGED |
| **I2 real drop (power check)** | delete the object's OWN detections for 14 days; passes and regional activity untouched | CHANGED |

I2 is essential: a system that answers UNCERTAIN to everything would win I1 and fail I2. Injection windows are drawn at random dates (seed fixed) within each season.

## 5. Strata

- **Season (never pooled across):** dry = Dec–Apr; transition = May, Oct–Nov; monsoon = Jun–Sep.
- **Within season, by current-window arm-P coverage:** A ≥ 0.70, B 0.30–0.50, C < 0.30.
- Arm-P coverage is ~1.0 outside outages, so arm-P strata are populated mainly by the injections and the SNPP outage. **Stated now:** the within-season coverage strata will be thin, and that is itself a finding: under an orbital model, low coverage is rare and comes from outages, not from weather.

## 6. Interpretation, written before the run

| Result | Meaning |
|---|---|
| P: few outage-attributable false alarms, C: many; P detects I2 | **The orbital opportunity model works. This is the demo, and SNPP is the lead case.** |
| P ≈ C on the outage | Opportunity modelling adds nothing over counts for partial loss. Report honestly |
| P suppresses I1 but misses I2 | It "works" by being insensitive. **Not a success** |
| M beats P on monsoon false alarms | Expected: M's advantage comes from circularity (prereg §1). Reported, never claimed |
| P raises many monsoon CHANGED, mostly REGIONAL_QUIET-annotated | The honest cost of no cloud data; a cloud mask is the fix, not a threshold change |
| Outage effect ≠ 0 in the 2025 same-season check | The counterfactual design is broken; do not interpret section 3 |

---
*[PROPOSED] values in §2, the I1/I2 design and the §5 season boundaries: approved as drafted.*

*Addenda below this line only.*

### Addendum 1 — 2026-09-29, pre-run arithmetic, BEFORE any verdict is computed

- **I2 as drafted is structurally underpowered.** Deleting 14 of 30 current-window days leaves ~16/30 ≈ 0.53 of normal activity. CHANGED needs P(θ_current < 0.5·θ_baseline) ≥ 0.95, so every arm is expected to miss I2 almost always, by construction. The interpretation row "P suppresses I1 but misses I2 → not a success" would fire for every arm without meaning anything.
  - **I2 (14 d) is run and reported as drafted**, labelled "expected near-zero power by construction".
  - **I2-30 is added as the power test:** the object's own detections are deleted for the whole 30-day current window. Correct response: CHANGED. The §6 row "misses I2" is evaluated on I2-30.
- **I1-30 is added alongside I1 (14 d):** one VIIRS satellite's passes are removed for the whole current window. By the same arithmetic, removing ~1/3 of VIIRS observations for 14 of 30 days cannot push a count below half, so I1 (14 d) cannot produce a count-based false alarm either.
  - I1 and I1-30 remove **NOAA-20**, the satellite with no outage in the pull, so the injection never overlaps a real one.
- **Injection windows:** 4 current-window end dates per season, seed 0, drawn from dates with ≥ 120 days of prior data. Every eligible SOURCE object is evaluated at each date.
  - Eligible = first detection on or before the baseline start.
- **Injection outcome is counterfactual, as in §3:**
  - I1: a false alarm = CHANGED with the injection and not CHANGED without it, same object and window.
  - I2: power = share CHANGED with the injection among objects not CHANGED without it and with ≥ 5 baseline detections.
- **Strata gap:** §5's coverage strata leave 0.50–0.70 unassigned. It is reported as its own row, "A–B gap", not merged into either.
- **Monsoon CHANGED rate, no injection:** reported per arm and season at the same random windows, with arm-P CHANGED annotated by REGIONAL_QUIET share (§2). There is no ground truth, so these are CHANGED *rates*, not false-alarm rates.
- **Monte Carlo:** 4,000 draws per posterior, seed 0.
