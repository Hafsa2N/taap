# Pre-registration — opportunity model, claim, and calibration rules

**Fixed 2026-09-28, BEFORE:** the pass-schedule tier is built · any Experiment A number is produced · the GIHS / WRI reference data is opened.
The SHA-256 of this file is recorded in `docs/prereg_phase4_opportunity.sha256`. Any later change must be a dated addendum below the line at the end, never an edit above it.

## 1. Why this exists

The ledger's MEDIUM tier ("satellite S could see L if the pass had a detection within 150 km") measures **regional detection activity**, not observation opportunity. Working VIIRS satellites, whose orbits don't change, go from 0.98–0.997 coverage (Jan–Mar 2025) to 0.19–0.23 (Jul 2025) (`phase4_ledger_note.md` §1, §4). This has two consequences:

- A regional shutdown (every source within 150 km stops) reads NOT_OBSERVED → UNCERTAIN. The tier cannot report it.
- Under this tier, Experiment A's low-coverage strata are the monsoon by construction, and it suppresses monsoon false alarms partly *because* it is circular.

The plan itself merged the two kinds of opportunity: `TAAP_DEFINITIVE_V10.md` failure-mode table maps "Cloud or no overpass → NOT_OBSERVED".

## 2. Decomposed opportunity model

Two dimensions, never collapsed into one:

| Dimension | Question | Answerable from our data? |
|---|---|---|
| **Orbital** | Did a satellite pass with this location inside its swath? | **Yes, for VIIRS**: 16-day repeat, 89% of NOAA-20/21 passes recur within 2 min (84% SNPP) |
| **Atmospheric** | Was the surface visible through the column? | **No.** We have no cloud data |

Per (object, pass slot) the ledger records:

| State | Meaning | Use |
|---|---|---|
| `NO_PASS` | no orbital opportunity (no scheduled pass, location outside the swath, or the satellite was out of service) | uninformative; excluded from θ |
| `PASS_DETECTED` | orbital opportunity; the object was detected | positive evidence |
| `PASS_NO_DETECTION` | orbital opportunity; nothing at the object | counts against θ; **also qualified:** |
| &nbsp;&nbsp;↳ `REGIONAL_ACTIVE` | the same pass detected something within 150 km | likely a real quiet source |
| &nbsp;&nbsp;↳ `REGIONAL_QUIET` | the same pass detected nothing within 150 km | **cloud OR regional stand-down; we cannot tell which** |

The regional-activity signal is a **disambiguator of PASS_NO_DETECTION**. It no longer defines opportunity.

**Orbital-opportunity construction (VIIRS: SNPP, NOAA-20, NOAA-21).**
- Pass slots are the 16-day-cycle positions of passes observed in the pull.
- A slot covers a location if dry-season detections from that slot, pooled over all cycles, reached within 150 km of it. The swath extent is estimated per slot, because edge-of-swath passes do not cover the whole AOI.
- **A satellite out of service is `NO_PASS`.** Out of service means zero detections across the whole AOI on a day when the other VIIRS satellites detected; example: SNPP 2026-04-28..06-02.
- Weight 1.0.

**MODIS (Terra, Aqua): LOW tier.** No 16-day repeat: the closest 10% of 16-day repeats are 21–38 min off, and daytime passes drifted (Aqua 13.9→15.2 IST, Terra 9.9→8.8 IST, first vs last passes). MODIS keeps its empirical MEDIUM-tier opportunity, down-weighted to `quality_weight_floor` = 0.3 [PLAN value], and is flagged in the feature inventory. MODIS objects never silently inherit a VIIRS-derived schedule.

## 3. Experiment A arms (fixed now; the detection rule is fixed in the Experiment A protocol before its run)

| Arm | Opportunity | Role |
|---|---|---|
| **P — pass schedule** | orbital (§2) | **Primary result** |
| M — activity-based | current MEDIUM tier | Comparison, **labelled circular** in every table and figure |
| C — count control | none (detections per day) | Baseline |

- **Arm P's θ counts every `PASS_NO_DETECTION`.** Its CHANGED verdicts are NOT suppressed by the regional qualifier. Each CHANGED is instead annotated with the share of its supporting no-detection slots that were `REGIONAL_QUIET`. Arm P is expected to produce **more monsoon false alarms than arm M**. That is the honest cost of having no cloud data, and it will be reported as such.
- **The SNPP outage is the lead case:** 2026-04-28..06-02 against the same calendar window in 2025 (SNPP working). It is valid under both P and M. Injections are the controlled supplement.
- **False CHANGED alerts are counted per coverage stratum *within season*,** never pooled across seasons (73.7× quarterly volume variation).

## 4. The claim, narrowed

- **Withdrawn:** "We know when we could not look."
- **Claim:** "We know when no satellite passed. When one passed and nothing was detected across the region, we flag that as ambiguous between cloud and a genuine regional stand-down, and say so rather than guessing."
- **Scene 5 narration:** not "we could not look", but "the satellite passed, nothing was detected across the district, and we cannot distinguish cloud from a regional stand-down."
- **Not claimed anywhere** until a literature review supports it: "more than any reviewed system does."

## 5. Calibration of ε (positional noise) and X (COMPLEX threshold)

**Floor, derived before measurement.** FIRMS reports each detection at the pixel centre. A point source anywhere inside a square pixel is displaced by up to √2/2 ≈ 0.71 footprint widths, 0.38 on average (uniform position). So ε below ~0.3 is implausible whatever the geolocation accuracy.

**Reference single sources.** A SOURCE object at d_norm 3.0 with ≥ 20 VIIRS detections qualifies if:
- it is matched one-to-one to a GIHS point: the only GIHS point within 1 km of the object, and the only SOURCE object within 1 km of that point;
- it is matched to nothing else within 2 km.

WRI power plants are matched by the same rule and reported **separately**. A plant can have several stacks, so WRI is expected to read wider.

**Estimators, fixed now (VIIRS detections only; each detection normalised by its own √footprint):**
- **ε** = 90th percentile of per-detection distance from the object's weighted centroid, over GIHS-matched reference objects.
- **X** = 95th percentile of object-level `spread_norm` over the same GIHS-matched reference objects.

**Reporting rules.**
- Report n (objects, detections), the WRI estimates alongside, and the ambiguity and COMPLEX rates each implies.
- **ε and X describe strong persistent sources** (the population GIHS finds). The direction of any bias relative to a typical object is **unknown**: large plants may spread wider (several hot spots), not tighter. No bound is claimed.
- **Source reuse is disclosed:** GIHS is used here to *measure sensor noise*, and later as a weak-label source. That reuses a source, not labels.
- **If fewer than 20 reference objects qualify:** ε and X stay null, and every object stays UNCALIBRATED.

## 6. Retrospective facility-status validation — inclusion rule (R1)

No such rule exists in the plan documents: `TAAP_DEFINITIVE_V10.md` §9.3 is "Lane B — new-event triage". This file is its pre-registered home. A facility with a documented status transition (e.g. a GEM operational-status date) enters the study only if **all** of these hold for its matched object:

1. `resolution == "DISCRETE"` with ε and X calibrated, i.e. `attribution_excluded == False`. A documented closure at one plant must not be tested against a thermal object that may cover several.
2. `state == "SOURCE"` as of the start of the pre-transition baseline window.
3. At least 50% of the object's opportunity comes from VIIRS orbital slots (arm-P opportunity), not MODIS.
4. The facility-to-object match is fixed before any post-transition data for that facility is examined.

---
*Addenda below this line only.*

### Addendum 1 — 2026-09-28, after opening the reference files, BEFORE any matching or estimate

- **GIHS geometry is POLYGON**, not point (25,544 features; fields include `Points_num`, `area`, `Type`). §5's "GIHS point" is read as the **polygon centroid**. No other GIHS field (area, Type, Points_num) is used for selection: adding filters now would be post hoc.
- **WRI in the bbox**: 60 plants (31 Coal, 20 Solar, 9 Hydro). Solar and hydro have no combustion signature, so §5's WRI matching is restricted to **combustion fuels** (Coal, Gas, Oil, Biomass, Waste, Petcoke, Cogeneration; here: Coal only).
- Files and checksums: `data/reference/gihs/GIHS_V3.0.rar` sha256 `9f7730c8…0026` (Zenodo 10.5281/zenodo.10570342, CC-BY-4.0); `data/reference/wri/global_power_plant_database.csv` sha256 `4b1f93e0…a7fc` (github.com/wri/global-power-plant-database).
- **X's scale.** COMPLEX compares against `spread_norm` as computed in `object_table` (all detections, normalised by the median footprint), so X is estimated on **that** statistic to be a usable threshold. A VIIRS-only, per-detection-normalised variant is reported alongside for information. "Matched to nothing else within 2 km" is read as: no other GIHS centroid within 2 km of the object, and no other SOURCE object within 2 km of the GIHS centroid.

### Addendum 2 — 2026-09-29, construction rules for the VIIRS pass schedule, BEFORE any arm-P ledger value is computed

- **Out-of-service rule replaced.** §2's literal rule ("zero AOI detections on a day when the other VIIRS satellites detected") fires on 69 SNPP / 28 NOAA-20 / 22 NOAA-21 days, mostly in July–August. That is activity coupling re-entering through the outage test. **New rule:** VIIRS satellite S is out of service on IST date D iff S has zero AOI detections on D **and** the other VIIRS satellites together have **≥ 50** AOI detections on D.
  - Measured basis: with the others at ≥ 50, P(S = 0) outside known outages is 0.000 for NOAA-20 and 0.0017 for NOAA-21.
  - Days it flags: SNPP 2024-11-04..06, 2025-11-12, 2026-03-10..12, 2026-04-28..06-02; NOAA-21 2026-01-08. All in active seasons.
  - Days where S = 0 and the others have < 50 are **undetermined, treated as in service**: the orbit is regular, so the pass is assumed. This errs toward arm P's honest cost (more monsoon false alarms), never toward suppression.
- **Slots.** Pass phase = t_mid modulo 16 days. Phases of one satellite within ±5 min of each other form one slot. A slot occurrence is its phase in each 16-day cycle over the pull.
- **Slot footprint.** A slot covers an object if dry-season (months 12, 01–04) detections from that slot, pooled over all cycles, came within 150 km of the object.
- **Matching actual passes to occurrences:** within ±10 min.
- **Unscheduled detections.** A detection of the object in an actual pass that matches no slot occurrence still counts as PASS_DETECTED: a detection proves a pass.

### Addendum 3 — 2026-09-29, slot-phase drift, BEFORE any arm-P CHANGED verdict or Experiment A number

- **Finding (schedule validation, not an outcome):**
  - Out of sample (slots built from passes before 2025-09-01, tested on later passes), the share of actual passes matching a slot is NOAA-20 1.000, NOAA-21 0.999, SNPP 0.926.
  - SNPP fails from 2026-07 (16 and 36 unmatched passes in Jul/Aug). Its median phase offset grows 2.2 → 3.5 → 5.5 → 8.0 → 11.0 min over 2025Q3–2026Q3; NOAA-20 grows 1.0 → 6.6 min; NOAA-21 stays ≤ 1 min.
  - A fixed slot phase would mis-label drifted passes as QUIET no-detections and double-count their detections, pushing SNPP's θ down in Jul–Aug 2026.
- **Rule change:**
  - **Slot phase is estimated causally.** An occurrence at time t uses the median phase of that slot's member passes in [t − 90 d, t). Before a slot has 90 days of history, it uses its first 90 days of member passes; this start-up exception is disclosed.
  - Slot *identity* (which passes form one slot) still comes from clustering the whole pull. That is structural (which orbit track), not an estimate of when.
  - Matching tolerance is unchanged at ±10 min.
- **Reported alongside every arm-P result:** the share of actual VIIRS passes that match no occurrence, by satellite and month.
