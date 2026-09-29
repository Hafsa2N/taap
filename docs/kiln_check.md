# Brick-kiln check (OSM) — 2026-09-28

Source: Overpass API, OSM snapshot `2026-09-28T11:02:46Z`. Queries saved alongside this note's session; reproduce with the tags below.

Tags queried: `man_made=kiln`, `man_made=works`, `industrial=brickworks|brickyard`, `craft=brick`, `product~brick`.
A name match on "bhatta" was tried and **discarded**: in Odia place names it matches villages and buildings (Aryabhatta, Sindhibhatta, …), not kilns.

| | bbox [81.3, 17.8, 87.5, 22.6] | inside Odisha admin boundary |
|---|---|---|
| `man_made=kiln` | 38 | 21 |
| `man_made=works` | 73 (3 brick-related) | 29 (2 brick-related) |
| brick-tagged features, any tag | 94 | 55 |
| distinct sites (features within 300 m merged) | 52 | **30** |

**[DATA]** Inside Odisha, 47 of 55 brick features fall in two 0.5° cells: around 21.5°N 83.5°E (31) and 22.5°N 85.0°E (16). 54 of 55 are polygons (ways).

**[INFERENCE]** That spatial pattern reflects where someone mapped, not where kilns are. Brick kilns are a widespread rural industry across eastern India. About 30 mapped sites for a state of ~155,000 km² is almost certainly a severe undercount. **[UNVERIFIED]** No independent kiln inventory for Odisha has been checked yet.

**[INFERENCE]** So OSM cannot tell us that kilns are rare. It tells us that OSM cannot be used to find or exclude them. `dist_osm_industrial` will read "far from industry" for almost every real kiln.

## DECISION

**Name brick kilns as a known confusion class now.** The OSM count cannot rule them out, and the design treats seasonality as evidence against industrial. Kilns fire through the dry season (roughly Nov–May) and stop for the monsoon, so they would land in OTHER/agricultural or UNCERTAIN.

Follow-up, measured on FIRMS data after Phase 3: count objects that are **spatially stable** (low centroid drift), **active in a dry-season-only pattern** and **low-FRP**. That is the kiln signature, and it measures the class directly instead of relying on OSM. Use the 30 OSM-mapped sites as a small labelled seed to check that the signature fires on known kilns.

## Update — land cover and reproducible rerun (scripts/kiln_check.py)

The rerun used tags only (no name matching). The main Overpass server timed out, so it was served by mirrors with older snapshots: bbox `2026-07-15`, Odisha `2026-05-31`. Result: **49 sites in the bbox, 28 inside the Odisha boundary.** The first run (main server, `2026-09-28`, including "brick kiln" name matches) found 52 and 30.

**[DATA]** ESA WorldCover 2021 (10 m), 1 km circular buffer around each of the 28 Odisha sites:
- median cropland fraction **0.62**
- **28/28** sites have ≥ 25% cropland; **21/28** have ≥ 50%
- cropland is the dominant class at **all 28**

**[DATA] Baseline** (`scripts/kiln_baseline.py`, seed 0, same 1 km buffer):

| points | n | median cropland | ≥ 50% cropland | cropland dominant |
|---|---|---|---|---|
| OSM kiln sites | 28 | 0.62 | 0.75 | 1.00 |
| random, statewide (inside Odisha boundary) | 200 | 0.22 | 0.32 | 0.41 |
| random, same 0.5° cells as the kilns | 200 | 0.54 | 0.55 | 0.66 |

**[INFERENCE]** Most of the kiln-vs-state gap is regional: the two mapped cells are themselves agricultural. Against the local baseline, kilns are only modestly more cropland-adjacent, and n = 28 is small. Either way, kilns sit where crop residue burning happens, so the confusion with the agricultural class is real. It does not come from anything specific to kilns.

**[INFERENCE]** A kiln-proximity feature built from OSM would mostly encode *where two mappers worked* (47 of 55 features sit in two 0.5° cells). That makes it a location proxy by the back door, which conflicts with the no-coordinates rule. Not recommended.
