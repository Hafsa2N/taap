# TAAP — Thermal Anomaly Attribution Prototype

> **In short:** TAAP uses NASA satellite data to find places in Odisha, India that stay hot for months, such as likely industrial sites, and tracks whether they are still active.
>
> **Result:** turned 729,070 satellite detections into 303 persistent heat sources.
>
> **Built with:** Python, FastAPI

![Timeline of one heat source across five satellites](docs/figures/ledger_timeline_armP.png)

*One heat source seen by five satellites. Red: heat detected. Beige and blue: no heat detected. Grey stripes: not observed. The shaded area is when the SNPP satellite was out of service, which TAAP treats as missing data, not as the site shutting down.*


**India's forest-fire alert system is built on the same NASA satellite feed, and — per the Forest Survey of India's 2019 technical documentation — it masks industrial and mining hotspots *out*.** That industrial signal goes nowhere. TAAP starts from it.

*(The FSI statement is cited from 2019 documentation as referenced in our planning notes. We have not verified current 2026 practice.)*

## What TAAP does

NASA FIRMS reports individual hot pixels. TAAP (prototype, Odisha, Sep 2024 – Aug 2026):

1. **Groups 729,070 real detections into persistent thermal sources:** 303 sources that recur on ≥ 20 days over ≥ 60 days without moving.
2. **Keeps an observation ledger per source.** For every satellite pass it records whether the source was **detected**, whether the satellite **passed but saw nothing**, or whether **no satellite passed at all**.
3. **Measures activity as P(detected | a satellite passed), not detections per day.** A satellite outage is then *missing evidence*, never *a shutdown*.
4. **Says how far the sensor can go.** Only sources whose detections are tight and unambiguous are marked as attributable to a single facility (85 of 303).

## The key idea: a three-state ledger

| State | Meaning | Effect on the activity estimate |
|---|---|---|
| `PASS_DETECTED` | a satellite passed and detected the source | evidence *for* activity |
| `PASS_NO_DETECTION` | a satellite passed, nothing here — qualified as *region active* or *region quiet (cloud **or** regional stand-down; we cannot tell which)* | evidence *against* |
| `NO_PASS` | no satellite could look (e.g. out of service) | **excluded** — "we did not look" is never "nothing was there" |

"Could look" is **orbital**: the VIIRS pass schedule is rebuilt from the data itself. The satellites repeat their ground track every 16 days, and 99.9–100% of later NOAA-20/NOAA-21 passes match slots learned from earlier ones. We have **no cloud data**, so a pass under cloud counts as "passed, saw nothing". It is flagged *region quiet*, not hidden.

## Measured capabilities

| Capability | Status | Evidence |
|---|---|---|
| Fetch 24 months of FIRMS data (5 satellites) with an audit gate | **YES** — 729,070 valid detections, gate PASS | `docs/audit_note.md` |
| Persistent sources from detections | **YES** — 303 SOURCE objects; population stable across association thresholds 2.0–3.0 (Jaccard ≥ 0.91) | `docs/experiments/exp0_association_sweep.md` |
| Attribution eligibility (DISCRETE / COMPLEX / AMBIGUOUS) | **YES** — positional noise measured on 32 GIHS-matched sources; 85 / 100 / 118 | `docs/calibration_eps_x.md` |
| Orbital observation ledger (VIIRS) | **YES** — coverage ≈ 1.0 all year except real outages; the SNPP outage (2026-04-28 → 06-02) appears as `NO_PASS` | `docs/phase4b_pass_schedule.md`, `docs/figures/ledger_timeline_armP.png` |
| Robustness to satellite loss | **YES, synthetic test** — removing one satellite: TAAP 0.0–0.6% false CHANGED vs a count system's 2.2–14% | `docs/experiments/exp_a.md` §2 |
| Detects real drops | **PARTIAL, synthetic test** — flags 55–69% of sources whose detections vanish for 30 days | `docs/experiments/exp_a.md` §2 |
| Evidence from the real SNPP outage | **NO** — the pre-registered validity check failed; not claimed | `docs/experiments/exp_a.md` §1, §4 |
| Cause category (industrial / forest / other) | **NO** — no classifier is trained | — |
| Service: API + analyst UI | **YES** — FastAPI service; verdicts, posteriors, lifecycle, pipeline replay and ingest computed per request from a SHA-256-verified snapshot of the real data (no database; no external tiles or APIs) | `src/api/`, `tests/test_api.py` |
| Reproducibility | **YES** — live replay of association on 9,561 raw detections reproduces all 7 persistent sources in the region exactly (Jaccard 1.000) | `POST /api/pipeline/replay` |

## What this does NOT do

- **We do not detect fires.** NASA does. TAAP starts after detection.
- **Not real-time.** It works on the FIRMS archive (standard product to 2026-06-30, near-real-time after). Even FIRMS "near-real-time" data arrives after processing delay.
- **No trained classifier yet.** No cause category and no classification confidence are produced anywhere.
- **Facility-level attribution covers 85 of 303 sources only.** The rest are sensor-limited (co-located sources merge under 375–750 m pixels) or ambiguous.
- **No cloud data.** "Passed but saw nothing anywhere nearby" is reported as *cloud or regional stand-down*, unresolved. In the monsoon that branch is 84% of passes.
- **No agency has stated a requirement for this.** It is a prototype built on public data.

## Known corrections — things dropped or corrected on measurement

1. **`saturation_state` deleted.** The foldover branch it existed for fired on 8 of 704,297 VIIRS detections, and plain saturation is identical to NASA's own "high" confidence class (FIRMS FAQ).
2. **FIRMS `type` column dropped.** It is absent from every near-real-time row, so a labelling function using it would have coverage correlated with satellite and period. (Our first step detector also mistook the monsoon for a labelling defect; comparing the same month across years fixed that.)
3. **Corroboration window 15 → 60 min.** The satellites are 22–50 min apart, not "minutes", and 15 min linked 0.23% of detections. The resulting `n_confirming_sensors` measures **co-detection within 60 minutes**, not independent confirmation: for persistent sources, P(second satellite detects | it could see) is 0.58 within 60 min and 0.54 a day later.
4. **"CLUSTERED" replaced by "COMPLEX".** Two sources closer than the association radius merge into one object, so distance *between* objects could never reveal them (3 of 46,055 fired). Spread *within* an object does.
5. **Activity-based observation opportunity found circular.** "A satellite could see here if it detected something nearby" made coverage track the season (0.98 → 0.21 for working satellites). It was replaced by the orbital pass schedule, and the claim was narrowed to: *"we know when no satellite passed; when one passed and nothing was detected across the region, we say it is ambiguous between cloud and a regional stand-down."*

**Failed validity check.** Experiment A's primary test (the real SNPP outage) failed its own pre-registered check: the same comparison in a no-outage year was not ≈ 0 (TAAP 7.4%). Under the locked protocol the real-outage result is therefore **not** presented as evidence. Only the synthetic injections are.

Pre-registrations are hash-locked (`docs/prereg_phase4_opportunity.md`, `docs/protocol_exp_a.md`); `tests/test_preregistration.py` fails if their fixed text changes.

## Architecture

```
FIRMS area API ─► scripts/00_fetch.py      (5-day chunks, SP + NRT, resumable, SHA-256 manifest)
               ─► scripts/01_audit.py      (normalise → corroborate → docs/audit_note.md, gate)
               ─► scripts/03_association_sweep.py  (detections → objects → lifecycle → resolution)
               ─► scripts/04_ledger.py      (activity-based ledger: comparison arm, labelled circular)
               ─► scripts/04b_pass_schedule.py (VIIRS orbital schedule → three-state ledger)
               ─► scripts/05_calibrate_noise.py (positional noise from GIHS reference sources)
               ─► scripts/06_experiment_a.py   (locked protocol: outage + injections)
               ─► scripts/make_snapshot.py     (frozen, checksummed snapshot of the real processed data)
               ─► scripts/serve.py             (FastAPI service + analyst UI over a snapshot)

src/ingest   firms.py · normalise.py · corroborate.py
src/objects  associate.py · lifecycle.py · regional.py
src/observe  passes.py · ledger.py · schedule.py · posterior.py
src/eval     exp_a.py            src/audit  checks.py · report.py
src/api      store.py (snapshot loader) · app.py (endpoints) · static/index.html (analyst UI, API client)
```

Every threshold lives in `config.yaml`, labelled `[PLAN]`, `[MEASURED]` or `[CHOICE, unvalidated]`.

## Tech stack

**Used — everything in the running system:**

| Layer | Technology |
|---|---|
| Language | Python 3.11 |
| Data processing | pandas, NumPy, PyArrow (Parquet) |
| Geospatial | H3 (object cells), Shapely + pyshp (GIHS polygons), own haversine/grid indexing; rasterio for the optional kiln check |
| Statistics | SciPy (Beta posteriors), NumPy Monte Carlo for verdicts |
| Service | FastAPI + Uvicorn, OpenAPI docs at `/docs` |
| Front end | One HTML page with vanilla JavaScript and SVG, served by the API; no framework, no CDN, no map tiles (works offline) |
| Storage | A versioned snapshot directory (Parquet + `manifest.json` with SHA-256 per file), verified at start-up |
| Testing | pytest (57 tests, including API end-to-end on the real snapshot and hash-locked pre-registrations) |
| Figures | Matplotlib |

**Planned, not built:** a PostGIS database, Docker packaging, a trained classifier (LightGBM) with explanations, context layers (OSM, land cover, forest boundaries), a hand-labelled validation set, user roles, and self-hosted map tiles. None of these are claimed anywhere in the demo.

## Install

Python **3.11** (geospatial wheels lag on newer versions).

```
py -3.11 -m venv .venv          # macOS/Linux: python3.11 -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt # pinned; requirements.in lists top-level deps
pytest                          # 57 tests
```

## Run the demo

**No data download needed.** `demo_snapshot/` (11.8 MB) is a frozen snapshot of the real processed data, committed with SHA-256 checksums.

```
python scripts/serve.py
# open http://127.0.0.1:8000        API docs: http://127.0.0.1:8000/docs
```

Demo mode and full mode run the same code; they differ only in the snapshot directory (`--data`). The service verifies every snapshot file against `manifest.json` at start-up.

| Endpoint | Computes, per request |
|---|---|
| `GET /api/sources?as_of=` | CHANGED / STABLE / UNCERTAIN for all 303 sources (TAAP and the count system) |
| `GET /api/sources/{id}` | lifecycle, rule trace and resolution, re-derived from the source's detections, checked against the snapshot |
| `GET /api/sources/{id}/ledger` | three-state ledger per satellite and the posterior P(detected \| pass) over a window |
| `POST /api/pipeline/replay` | association → lifecycle → resolution on raw detections around the lead source |
| `POST /api/ingest` | a raw FIRMS CSV through the normaliser (quarantine, nulled fields, idempotency) |

Demo walkthrough: `docs/demo_script.md`. Clean-machine commands: `docs/demo_runbook.md`.

## Data and licences

NASA FIRMS (VIIRS SNPP/NOAA-20/NOAA-21, MODIS Terra/Aqua); GIHS V3.0 (Zenodo 10.5281/zenodo.10570342, CC-BY-4.0); WRI Global Power Plant Database; OpenStreetMap via Overpass (ODbL) for the kiln check; ESA WorldCover 2021. Raw data is not committed; `data/MANIFEST.csv` lists every file with its SHA-256.
