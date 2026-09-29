# Feature inventory

Every candidate feature, its status and what it may be claimed to mean. A feature marked
**PROVISIONAL** must not be described externally (slides, narration, write-up) in the terms of its
intended meaning until the blocking test resolves.

| Feature | Kind | Status | May be claimed as | Blocking test / reason |
|---|---|---|---|---|
| `n_confirming_sensors` | activity exists | **PROVISIONAL** | "number of satellites that detected this place within 60 min" | At a 60-min window it may measure *"was the source still burning an hour later"* (recurrence) rather than *"two sensors independently confirmed it"*. The window sweep plateau cannot separate these: it comes from orbital geometry. **Not "independent cross-sensor confirmation"** until the Phase-4 opportunity test (P(B detects \| B could see it)) resolves it. |
| `confidence_class` | activity exists | active | NASA confidence class (l/n/h). For VIIRS, `h` = saturated by definition (FIRMS FAQ) | — |
| `saturation_state` | activity exists | **DELETED** | — | Audit Q2: foldover fraction 0.00001. Q3: plain saturation duplicates VIIRS `h`. |
| `fire_type` (FIRMS `type`) | — | **AUDIT ONLY** | never a feature, never a label | Absent from all NRT rows: label coverage would correlate with satellite (NOAA-21) and period. Also on the plan's never-feature list. |
| `version_class` (SP/NRT) | provenance | active, for ablation | processing path | Q4: VIIRS SP→NRT volume effect ×1.01 (inside the placebo null); Terra not identified |
| `spread_norm` | activity persists / resolution | active | within-object spread in footprint widths | Defines COMPLEX once X is measured |
| `resolution` / `attribution_excluded` | resolution | calibrated (eps 1.03, X 1.05; 32 GIHS refs) | SOURCE objects only: DISCRETE / COMPLEX / AMBIGUOUS | eps biased low by truncation; `ambiguous_frac` 0.2 is an unvalidated choice that decides most AMBIGUOUS labels. For EVENTs, spread = fire movement, not co-location |
| regional r5 features | context | **PROVISIONAL** | — | As-of dates in the monsoon give near-empty 30-day windows (0 dispersed members on 2026-08-30); needs season-aware windows |
| ledger opportunity, MEDIUM tier | observation | **CIRCULAR — comparison arm only** | "regional detection activity near the object" | Coverage tracks season (0.98 → 0.21 for working VIIRS). Never to be called "observation opportunity". See prereg_phase4_opportunity.md |
| ledger opportunity, VIIRS pass schedule | observation | planned (primary) | "a VIIRS satellite passed with the object in its swath" | Says nothing about cloud; PASS_NO_DETECTION carries a REGIONAL_ACTIVE/QUIET qualifier |
| ledger opportunity, MODIS | observation | LOW tier, weight 0.3 | "regional activity seen by a drifting MODIS orbit" | No 16-day repeat (orbit drift); never inherits a VIIRS schedule |
