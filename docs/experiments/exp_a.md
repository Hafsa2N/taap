# Experiment A — results

Run 2026-09-29 02:58 UTC under `protocol_exp_a.md` (locked; fixed-part SHA-256 `4a1f5d8d68f12f9b…`) and its Addendum 1. 303 SOURCE objects; eligibility = first detection on or before the baseline start. Current window 30 d, baseline 90 d before it. CHANGED = activity at least halved with 95% posterior probability (P, M) or count at least halved (C).

Epistemic labels: every number here is **[EXPERIMENTAL RESULT]** on this pull. Injection rows are **SYNTHETIC** manipulations of real data; the SNPP outage is **REAL**.

## 1. Primary: the SNPP outage (real, no injection)

Counterfactual: each arm's verdict with the data as observed, against the same arm with SNPP removed from both windows. An alarm that disappears without SNPP was caused by the coverage loss alone. The 2025 row is the same comparison when SNPP was working: it should be ~0 for every arm.

| window | arm | eligible | CHANGED actual | CHANGED without SNPP | UNCERTAIN actual | outage-attributable false alarm rate [95% CI] | reverse flips | P: mean REGIONAL_QUIET share of those alarms |
|---|---|---|---|---|---|---|---|---|
| SNPP outage (2026) | P — pass schedule (primary) | 302 | 26 | 24 | 0 | 0.010 [0.000, 0.023] (n=302) | 1 | 0.08577 |
| SNPP outage (2026) | M — activity-based (CIRCULAR) | 302 | 22 | 17 | 15 | 0.020 [0.007, 0.036] (n=302) | 1 |  |
| SNPP outage (2026) | C — count control | 302 | 171 | 125 | 0 | 0.152 [0.113, 0.195] (n=302) | 0 |  |
| same-season check (2025) | P — pass schedule (primary) | 270 | 54 | 35 | 0 | 0.074 [0.044, 0.107] (n=270) | 1 | 0.2825 |
| same-season check (2025) | M — activity-based (CIRCULAR) | 270 | 21 | 20 | 15 | 0.015 [0.004, 0.030] (n=270) | 3 |  |
| same-season check (2025) | C — count control | 270 | 155 | 142 | 0 | 0.052 [0.030, 0.078] (n=270) | 1 |  |

## 2. Supplement: injections (SYNTHETIC)

End dates (seed 0): dry: 2025-03-12, 2025-12-17, 2026-01-20, 2026-03-18, transition: 2025-05-02, 2025-05-22, 2025-11-18, 2026-05-08, monsoon: 2025-09-24, 2026-06-13, 2026-07-02, 2026-08-21. I1 removes NOAA20.

### I1 — coverage loss. Correct response: no CHANGED. False alarm = CHANGED with injection, not without.

By season:

| injection | season | C | M | P |
|---|---|---|---|---|
| I1 (14 d) | dry | 0.022 [0.013, 0.032] (n=1054) | 0.002 [0.000, 0.005] (n=1054) | 0.000 [0.000, 0.000] (n=1054) |
| I1 (14 d) | monsoon | 0.033 [0.022, 0.043] (n=1200) | 0.003 [0.001, 0.007] (n=1200) | 0.003 [0.000, 0.006] (n=1200) |
| I1 (14 d) | transition | 0.048 [0.036, 0.062] (n=1120) | 0.007 [0.003, 0.012] (n=1120) | 0.006 [0.002, 0.011] (n=1120) |
| I1-30 | dry | 0.091 [0.075, 0.107] (n=1054) | 0.005 [0.001, 0.009] (n=1054) | 0.002 [0.000, 0.005] (n=1054) |
| I1-30 | monsoon | 0.071 [0.055, 0.087] (n=1200) | 0.004 [0.001, 0.008] (n=1200) | 0.005 [0.002, 0.009] (n=1200) |
| I1-30 | transition | 0.140 [0.117, 0.164] (n=1120) | 0.007 [0.003, 0.012] (n=1120) | 0.004 [0.001, 0.007] (n=1120) |

By arm-P coverage stratum under the injection:

| injection | stratum | C | M | P |
|---|---|---|---|---|
| I1 (14 d) | A (>=0.70) | 0.032 [0.026, 0.040] (n=2708) | 0.004 [0.002, 0.007] (n=2708) | 0.003 [0.001, 0.006] (n=2708) |
| I1 (14 d) | A-B gap (0.50-0.70) | 0.042 [0.026, 0.062] (n=666) | 0.003 [0.000, 0.008] (n=666) | 0.002 [0.000, 0.005] (n=666) |
| I1-30 | A (>=0.70) | 0.083 [0.065, 0.102] (n=842) | 0.005 [0.001, 0.010] (n=842) | 0.001 [0.000, 0.004] (n=842) |
| I1-30 | A-B gap (0.50-0.70) | 0.102 [0.087, 0.117] (n=2492) | 0.006 [0.003, 0.009] (n=2492) | 0.004 [0.002, 0.007] (n=2492) |
| I1-30 | B (0.30-0.50) | 0.350 [0.194, 0.500] (n=40) | 0.000 [0.000, 0.000] (n=40) | 0.000 [0.000, 0.000] (n=40) |

### I2 — real drop (object's own detections deleted). Correct response: CHANGED.

Power among objects not CHANGED without the injection and with >= 5 baseline detections. I2 (14 d) is expected near-zero by construction (Addendum 1); I2-30 is the power test.

| injection | season | C | M | P |
|---|---|---|---|---|
| I2 (14 d) | dry | 0.209 [0.181, 0.239] (n=659) | 0.052 [0.036, 0.068] (n=804) | 0.038 [0.026, 0.052] (n=812) |
| I2 (14 d) | monsoon | 0.422 [0.362, 0.480] (n=244) | 0.099 [0.076, 0.122] (n=659) | 0.197 [0.165, 0.230] (n=554) |
| I2 (14 d) | transition | 0.450 [0.408, 0.495] (n=404) | 0.098 [0.075, 0.122] (n=707) | 0.138 [0.110, 0.166] (n=701) |
| I2-30 | dry | 1.000 [1.000, 1.000] (n=659) | 0.735 [0.689, 0.776] (n=804) | 0.686 [0.639, 0.731] (n=812) |
| I2-30 | monsoon | 1.000 [1.000, 1.000] (n=244) | 0.393 [0.349, 0.434] (n=659) | 0.554 [0.498, 0.608] (n=554) |
| I2-30 | transition | 1.000 [1.000, 1.000] (n=404) | 0.676 [0.620, 0.724] (n=707) | 0.663 [0.612, 0.713] (n=701) |

## 3. CHANGED rates without injection (no ground truth: rates, not false-alarm rates)

| season | arm | CHANGED rate [95% CI] | UNCERTAIN rate | P: mean REGIONAL_QUIET share of CHANGED |
|---|---|---|---|---|
| dry | C | 0.181 [0.156, 0.207] (n=1054) | 0 |  |
| dry | M | 0.044 [0.031, 0.057] (n=1054) | 0.003 |  |
| dry | P | 0.036 [0.025, 0.048] (n=1054) | 0 | 0.047 |
| monsoon | C | 0.399 [0.369, 0.430] (n=1200) | 0 |  |
| monsoon | M | 0.053 [0.039, 0.068] (n=1200) | 0.372 |  |
| monsoon | P | 0.141 [0.120, 0.164] (n=1200) | 0 | 0.462 |
| transition | C | 0.328 [0.294, 0.361] (n=1120) | 0 |  |
| transition | M | 0.057 [0.041, 0.074] (n=1120) | 0.005 |  |
| transition | P | 0.062 [0.045, 0.079] (n=1120) | 0 | 0.11 |


## 4. Reading against the pre-registered interpretation table (§6) — written AFTER the results

| §6 row | Verdict on this run |
|---|---|
| **"Outage effect ≠ 0 in the 2025 same-season check → the counterfactual design is broken; do not interpret section 3"** | **TRIGGERED.** 2025, SNPP working: P 0.074 [0.044, 0.107], M 0.015, C 0.052. **§1 is not interpreted as evidence.** |
| "P: few outage FAs, C: many; P detects I2" | **Supported by the injections, not by the real outage.** I1 false alarms: P 0.000–0.006, C 0.022–0.140 (all seasons, both durations). I2-30 power: P 0.55–0.69. |
| "P suppresses I1 but misses I2 → not a success" | **Not triggered.** P's I2-30 power is 0.686 (dry), 0.663 (transition), 0.554 (monsoon): not insensitivity. But **31–45% of sources whose own detections vanished for a whole month were not flagged**; see limits. |
| "M beats P on monsoon false alarms" | **Yes, via circularity.** Monsoon CHANGED rate: M 0.053 against P 0.141, with M UNCERTAIN on 0.372 of monsoon windows. M's I2-30 monsoon power is also lower (0.393 vs 0.554): its suppression costs sensitivity. |
| "P raises many monsoon CHANGED, mostly REGIONAL_QUIET" | **Partly.** P's monsoon CHANGED rate is 0.141 (dry 0.036). The mean REGIONAL_QUIET share of those alarms is 0.46: substantial, not "mostly". |

## 5. Post-hoc observations (NOT pre-registered; hypotheses, not findings)

- **Why the design check failed [INFERENCE].** Removing a *working* satellite also changes the verdicts: it takes away a third of the VIIRS evidence, so objects near the threshold flip. The counterfactual assumed removal is neutral when nothing is wrong, and it is not.
- **An excess-over-check reading** (outage flips minus check flips) would give P −6.4 pp, M +0.5 pp, C +10.0 pp. That suggests only the count control is outage-sensitive. **This comparison was not pre-registered and must not be reported as the result.** A future protocol could pre-register it, e.g. over many no-outage windows as a null distribution.
- **Unexplained:** P's 2025 check is the largest (19 more CHANGED with SNPP than without, REGIONAL_QUIET share 0.28). Something about SNPP's 2025-06 data pushes P toward CHANGED. Not investigated.

## 6. Limits

- **The control's power is trivial.** C's 1.000 on I2-30 is automatic: deleting all of an object's detections sets its count to zero. The same rule gives C a 0.18–0.40 CHANGED rate on unmanipulated windows.
- **P's power is limited by weak sources.** A source detected on few passes has a wide posterior, and cannot be shown to have halved at 95% probability within 30 days. Power by baseline activity has not been broken out yet.
- **Injection units are object × date,** with confidence intervals from resampling objects. 4 end dates per season is small for the season-level rates.
- **Coverage strata are thin under arm P,** as predicted in the protocol: I1 populates only A, the A–B gap and (for I1-30) 40 rows of B. Stratum C is empty. Low orbital coverage comes from outages, not weather.
