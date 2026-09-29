## 4. It is the monsoon, not the SP->NRT switch

**[DATA]** VIIRS coverage in July 2025 (SP) is 0.19-0.23; in July 2026 (NRT) it is 0.18-0.23. The collapse in coverage after 2026-07-01 in the timeline has the same size as the one a year earlier on the standard product. For working VIIRS satellites, MEDIUM-tier coverage goes from 0.98-0.997 (Jan-Mar 2025) to 0.19-0.23 (Jul 2025). Their orbits did not change.

## 5. An activity-independent pass schedule is feasible for VIIRS

**[DATA]** 89% of NOAA-20 / NOAA-21 passes (84% for SNPP) recur exactly one 16-day cycle later, within 2 min (median offset 0.0-0.5 min). **[INFERENCE]** Most of the rest are real passes that left no detection. So a geometric pass schedule can be built from the dry-season passes alone, with no TLEs, and it does not depend on detection activity. **[DATA]** Aqua and Terra show no 16-day repeat (median offset 50-62 min), consistent with drifting orbits, so the schedule approach does not extend to MODIS. Built as arm P: see `phase4b_pass_schedule.md`.

## Queued

- Opportunity-conditioned corroboration for EVENT objects (transients), where persistence and confirmation can differ; here, SOURCE objects only.
- IST-vs-UTC day boundary: the outage window in IST dates includes one SNPP pass at each edge (23 detections), because passes near 20:00 UTC fall on the next IST date.
