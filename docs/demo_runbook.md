# Demo runbook

How to launch the TAAP service from a clean machine. Windows PowerShell shown; macOS/Linux equivalents in comments.

## 1. Prerequisites

- Python **3.11** (`py -3.11 --version` → 3.11.x). Not 3.12+.
- A browser. **No network is needed**: no map tiles, no CDNs, no external APIs.

## 2. Install

```
cd taap
py -3.11 -m venv .venv                 # macOS/Linux: python3.11 -m venv .venv
.venv\Scripts\activate                 # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## 3. Launch (demo mode)

```
python scripts/serve.py
```

- Open **http://127.0.0.1:8000**. The API documentation is at **http://127.0.0.1:8000/docs**.
- Demo mode loads `demo_snapshot/`, a frozen, SHA-256-verified snapshot of the **real** processed data. Only `raw/SYNTHETIC_corrupted_*.csv` is synthetic, and it is labelled as such.
- The service runs the same `src/` modules as the batch pipeline on every request: verdicts, posteriors, lifecycle, resolution, pipeline replay and ingest. To serve another snapshot: `python scripts/serve.py --data <dir>`.

## 4. Rebuild the snapshot from raw FIRMS data (optional, ~30 min)

```
copy .env.example .env                 # paste a FIRMS MAP_KEY after FIRMS_MAP_KEY=
python scripts/00_fetch.py             # resumable
python scripts/01_audit.py             # -> docs/audit_note.md, GATE: PASS
python scripts/03_association_sweep.py # objects, lifecycle, resolution
python scripts/04_ledger.py            # activity-based ledger (comparison arm)
python scripts/04b_pass_schedule.py    # orbital pass schedule + three-state ledger
python scripts/05_calibrate_noise.py   # needs data/reference/{gihs,wri}
python scripts/06_experiment_a.py      # -> docs/experiments/exp_a.md
python scripts/make_snapshot.py        # -> demo_snapshot/ (+ manifest.json)
```

## 5. Pre-recording dry run — all six must pass before recording

| # | Action | Pass condition |
|---|---|---|
| 1 | `python -m pytest` | `57 passed` |
| 2 | `python scripts/serve.py` | `Uvicorn running on http://127.0.0.1:8000` |
| 3 | open `http://127.0.0.1:8000/api/health` | `"integrity": {"checked": true, "files": 10, "mismatched": [], "ok": true}` |
| 4 | open `http://127.0.0.1:8000` | top bar: **Service live** · *10 files SHA-256 verified* · As of **2026-05-31**; headline figures *Count system: CHANGED 171 · TAAP: CHANGED 23*; case file **TO-00071**: TAAP **STABLE**, count system **CHANGED**; ledger SNPP row shows **NO PASS**; Q5 ends *matches the frozen snapshot ✓* |
| 5 | *Operations* → 25 km → **Run replay** | `9,561 raw detections → 425 objects`; 7 sources, all `1.000 exact`, `← lead` on TO-00071 |
| 6 | *Ingest*: **Reset session**, then **NOAA20_SP** twice, then **Corrupted copy (SYNTHETIC)** | first: new rows **3034**; second: new rows **0**; corrupted: quarantined **15**, new rows **0** |

If any step fails, do not record. See the fallbacks in `docs/demo_script.md`.
