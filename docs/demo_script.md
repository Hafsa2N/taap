# Demo script — 3 min 45 s

**Setup:** `python scripts/serve.py`, then a full-screen browser on `http://127.0.0.1:8000`, zoom 90–100%. The *As of* selector in the top bar should read **2026-05-31** (the default). Before recording, click **Reset session** in the Ingest panel. One tab only, no slides.

**Rules for what you say:**
- Every number is computed by the running service from the frozen **real** snapshot. The only synthetic things are the corrupted ingest file and the Experiment A injection rows, and both carry red **SYNTHETIC** badges; say "synthetic" when you show them.
- **Never** say "classified as industrial", "confidence", "real-time", or "independently confirmed".
- **Never** name the facility behind TO-00071.

---

### 1. Problem, and it's live · 0:00–0:25

**Show:** the top of the page. Point at the top bar (*Service live*, *10 files SHA-256 verified*), then at the row of headline figures.

**Say:**
> "India's forest-fire alert system runs on NASA's fire feed, and its 2019 documentation describes masking industrial and mining hotspots out. We work on that discarded signal. This is TAAP running as a service. It's serving a frozen snapshot of 729,000 real detections, every file checksum-verified at start-up, and everything you'll see is computed by the pipeline code on request."

**Then say:**
> "In the 30 days to May 31, a count-based system flags 171 of these sources as changed, and TAAP flags 23. There's no ground truth here, so we don't claim all the difference is errors. But a count system can't tell a season or a satellite outage from a shutdown. Here's why."

**Expected:** headline figures *Real detections 729,070 · Persistent sources 303 · Attributable 85 · Count system: CHANGED 171 · TAAP: CHANGED 23 · TAAP: UNCERTAIN 0*. The map card header shows *303 verdicts in ~120 ms*.

---

### 2. Where, and what supports it · 0:25–0:55

**Show:** the map (grey = all detections, circles = persistent sources), the ringed **TO-00071**, then panel questions 1–2.

**Say:**
> "700,000 hot pixels become 303 persistent sources: places that burn on at least 20 days across two months without moving. TO-00071 has 924 detections on 371 days, from all three VIIRS satellites, all at night. We give coordinates, not a facility name: naming a plant is an attribution claim."

---

### 3. The ledger: a real satellite outage · 0:55–1:50

**Show:** scroll to **Observation ledger** (preset *Mar–Jul 2026*). Point at the SNPP row.

**Say:**
> "Instead of counting detections, TAAP keeps a ledger. For every satellite pass: did it see the source, did it pass and see nothing, or did no satellite pass at all? The pass schedule is rebuilt from the data, because these satellites repeat their ground track every 16 days. From April 28 to June 2 this year, the SNPP satellite delivered nothing. That's this NO PASS block. The other satellites kept looking."

**Show:** panel question 3 (as of **2026-05-31**).

**Say:**
> "For the 30 days to May 31, a count-based system sees 21 detections against 145 before, and calls it CHANGED: a shutdown. TAAP says STABLE, at 71% orbital coverage. A missing satellite is missing evidence, not a shutdown. One honest caveat: this is one source, and our aggregate test on this outage failed its own pre-registered validity check. So this is an illustration, not proof."

---

### 4. What we can't know · 1:50–2:20

**Show:** in the monthly verdict strip, click the **July 2026** cell (or pick *2026-07-31* in the top-bar *As of* selector). Point at questions 6 and 7.

**Say:**
> "July, monsoon. Both systems say CHANGED. But TAAP shows why it isn't sure: 79% of the empty passes saw nothing anywhere nearby. That's cloud or a regional stand-down, and without cloud data we can't tell which. So the next step it recommends isn't 'shutdown', it's 'check imagery before acting'."

---

### 5. Why this state, re-computed · 2:20–2:45

**Show:** question 5, then the line *Re-computed on the server from 924 detections in ~25 ms · matches the frozen snapshot ✓*. Click the **Complex** filter, then **All**.

**Say:**
> "Every state comes with its rule trace, and the server has just recomputed it from the raw detections: 371 days, 50 metres of drift, spread inside the pixel noise we measured on reference sites. So this one is attributable. For 218 of the 303 it isn't: sources merge under one pixel, or the grouping is ambiguous. We say so instead of guessing."

---

### 6. The pipeline, running · 2:45–3:25

**Show:** scroll to **Operations**. Set **25 km** and click **Run replay**.

**Say:**
> "This re-runs the pipeline live: 9,500 raw detections around this source, association into objects, lifecycle, resolution, in under half a second. Every persistent source it finds matches the snapshot exactly, TO-00071 included."

**Then (Ingest panel):** click **NOAA20_SP**, click it again, then **Corrupted copy (SYNTHETIC)**.

**Say:**
> "Ingest: a real NASA file, 3,034 rows. The same file again adds zero. And a deliberately corrupted copy, which is synthetic, labelled: impossible coordinates and dates are quarantined with a reason, a bad brightness value is nulled but the row kept, and re-delivered pixels are recognised as duplicates."

**Expected:** the replay console lists 7 sources, all `1.000 exact`, with `← lead` on TO-00071. Ingest shows *new rows 3034*, then *new rows 0*, then *quarantined 15 … new rows 0*.

---

### 7. Evidence and limits · 3:25–3:45

**Show:** **Evidence behind the claims**.

**Say:**
> "In a synthetic test on real data, removing a satellite makes a count system raise up to 14% false alarms, TAAP under 1%, while TAAP still catches 55 to 69% of sources that really go dark. Our failed validity check is listed too. What this isn't: a fire detector, real-time, or a classifier. There's no trained classifier and no cloud data yet. What it is: persistent sources, and an honest record of when we could and couldn't see them."

---

## Fallbacks

| If this fails | Do this |
|---|---|
| Port 8000 busy | `python scripts/serve.py --port 8010`, open `http://127.0.0.1:8010` |
| Page loads but a panel says *service error* | Show `http://127.0.0.1:8000/docs`, run `GET /api/sources/71` and `POST /api/pipeline/replay` from Swagger ("Try it out"). Same computation, raw JSON |
| Browser trouble altogether | Show `docs/figures/ledger_timeline_armP.png` for scene 3, `docs/experiments/exp_a.md` §2 and §4 for scene 7, and run `python -m pytest tests/test_api.py -v` for the pipeline and ingest claims |
| Replay slower than expected | Use 25 km (≈ 0.4 s); 50 km takes ≈ 1–2 s |
| Ingest shows 0 new rows on the first click | The session already holds the file: click **Reset session** first |
| The page looks like an older version | Hard refresh (Ctrl+F5). The server sends `no-store`, so this should not happen |
| "Which plant is it?" | "We don't name it. That's an attribution claim we haven't validated; the coordinates are on screen." |
| "How accurate is the classification?" | "There's no classifier yet. What we measure is persistence and observability." |
