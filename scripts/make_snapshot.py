"""Freeze a reproducible demo snapshot of the REAL processed data for the TAAP service.

    python scripts/make_snapshot.py            # -> demo_snapshot/ (+ manifest.json with SHA-256 per file)

The service (src/api) reads only a snapshot directory, so demo mode and full mode run the same
code path; they differ only in which directory is loaded. Contents:

    sources.parquet            the persistent SOURCE objects (from scripts/03 + calibration) + reference context
    source_detections.parquet  every real detection belonging to those sources, with association margins
    region_detections.parquet  ALL real detections within REGION_KM of the lead source (for live pipeline replay)
    ledger.parquet             the orbital (arm P) observation ledger for the sources (scripts/04b)
    density.parquet            detection density on a 0.05 deg grid (map background; no tile server needed)
    evidence.json              Experiment A results as reported in docs/experiments/exp_a.md
    config.yaml                the exact configuration that produced the snapshot
    raw/                       two real FIRMS CSV chunks, and one SYNTHETIC corrupted copy for the quarantine demo
"""
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd

from src.config import ROOT, load_config, resolve

LEAD = 71
REGION_KM = 50
RAW_CHUNKS = ["VIIRS_NOAA20_SP_20260424_5d.csv", "VIIRS_SNPP_SP_20260424_5d.csv"]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    cfg = load_config()
    out = ROOT / "demo_snapshot"
    if out.exists():
        shutil.rmtree(out)
    (out / "raw").mkdir(parents=True)
    proc = ROOT / "data" / "processed"

    det = pd.read_parquet(resolve(cfg, "interim") / "detections.parquet").reset_index(drop=True)
    a = pd.read_parquet(proc / "assignments.parquet")
    objs = pd.read_parquet(proc / "objects.parquet").set_index("object_id")
    src = objs[objs["state"] == "SOURCE"].copy()

    # reference context (proxies): nearest GIHS centroid and WRI combustion plant
    sys.path.insert(0, str(ROOT / "scripts"))
    cal = __import__("05_calibrate_noise")
    from src.objects.associate import _haversine
    for name, pts in (("gihs_km", cal.gihs_points(cfg["aoi"]["bbox"])), ("wri_km", cal.wri_points(cfg["aoi"]["bbox"]))):
        d = _haversine(src["lat"].to_numpy()[:, None], src["lon"].to_numpy()[:, None],
                       pts["lat"].to_numpy()[None, :], pts["lon"].to_numpy()[None, :])
        src[name] = (d.min(axis=1) / 1000).round(2)
    keep = ["lat", "lon", "n_det", "n_days", "first_t", "last_t", "source_t", "event_t", "drift_m", "spread_norm",
            "frac_ambiguous", "median_footprint_km2", "resolution", "attribution_excluded", "h3_r8", "gihs_km", "wri_km"]
    src[keep].reset_index().to_parquet(out / "sources.parquet", index=False)

    cols = ["det_id", "latitude", "longitude", "ts_utc", "date_ist", "satellite", "sensor_family", "frp", "bt_mir",
            "confidence_class", "daynight", "footprint_km2", "version_class", "n_confirming_sensors"]
    dd = det[cols].copy()
    dd["object_id"] = a["object_id"].to_numpy()
    dd["n_candidates"] = a["n_candidates"].to_numpy()
    dd["margin"] = a["margin"].to_numpy()
    dd[dd["object_id"].isin(set(src.index))].to_parquet(out / "source_detections.parquet", index=False)

    lead = src.loc[LEAD]
    dist = _haversine(det["latitude"].to_numpy(), det["longitude"].to_numpy(), lead["lat"], lead["lon"]) / 1000
    region = det.loc[dist <= REGION_KM, cols]
    region.to_parquet(out / "region_detections.parquet", index=False)

    led = pd.read_parquet(proc / "observation_daily_armP.parquet")
    led[led["object_id"].isin(set(src.index))].to_parquet(out / "ledger.parquet", index=False)

    w, s, e, n = cfg["aoi"]["bbox"]
    step = 0.05
    g = pd.DataFrame({"row": ((det["latitude"] - s) / step).astype(int), "col": ((det["longitude"] - w) / step).astype(int)})
    g.groupby(["row", "col"]).size().rename("n").reset_index().to_parquet(out / "density.parquet", index=False)

    evidence = {
        "source": "docs/experiments/exp_a.md (protocol docs/protocol_exp_a.md, locked)",
        "rows": [
            {"claim": "False CHANGED when one satellite is removed from a window", "P": "0.000–0.006", "M": "0.002–0.007",
             "C": "0.022–0.140", "status": "SYNTHETIC injection on real data"},
            {"claim": "Catches a source whose own detections vanish for 30 days", "P": "0.55–0.69", "M": "0.39–0.74",
             "C": "1.00 (automatic: count goes to zero)", "status": "SYNTHETIC injection on real data"},
            {"claim": "Share of sources flagged CHANGED per window, no manipulation", "P": "dry 0.036 · transition 0.062 · monsoon 0.141",
             "M": "≈0.05, UNCERTAIN on 0.37 of monsoon windows (circular)", "C": "dry 0.181 · transition 0.328 · monsoon 0.399",
             "status": "REAL data — rates, not error rates (no ground truth)"},
            {"claim": "Real SNPP outage 2026-04-28 → 06-02 as evidence", "P": "—", "M": "—", "C": "—",
             "status": "NOT CLAIMED — pre-registered validity check failed (2025 check: P 0.074, M 0.015, C 0.052)"},
        ]}
    (out / "evidence.json").write_text(json.dumps(evidence, indent=1, ensure_ascii=False), encoding="utf-8")
    shutil.copy(ROOT / "config.yaml", out / "config.yaml")

    raw = resolve(cfg, "raw")
    for f in RAW_CHUNKS:
        shutil.copy(raw / f, out / "raw" / f)
    # SYNTHETIC corrupted copy of a real chunk, for the quarantine demo. Corruptions are deterministic and listed here.
    lines = (raw / RAW_CHUNKS[0]).read_text(encoding="utf-8").splitlines()
    hdr, body = lines[0], lines[1:31]
    cols_raw = hdr.split(",")
    bad = []
    for k, ln in enumerate(body):
        f = ln.split(",")
        if k % 6 == 0:
            f[cols_raw.index("latitude")] = "95.0"                         # impossible latitude -> quarantine
        elif k % 6 == 1:
            f[cols_raw.index("acq_date")] = "2026-13-01"                   # impossible date -> quarantine
        elif k % 6 == 2:
            f[cols_raw.index("bright_ti4")] = "9999"                        # bad brightness -> field nulled, row kept
        elif k % 6 == 3:
            f[cols_raw.index("longitude")] = "70.0"                         # outside the AOI -> quarantine
        bad.append(",".join(f))
    (out / "raw" / f"SYNTHETIC_corrupted_{RAW_CHUNKS[0]}").write_text("\n".join([hdr] + bad + body[:5]) + "\n", encoding="utf-8")

    files = sorted(p for p in out.rglob("*") if p.is_file())
    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "description": "Frozen snapshot of the REAL TAAP processed data (NASA FIRMS, Odisha bbox, "
                       f"{det['date_ist'].min()} to {det['date_ist'].max()}). Only raw/SYNTHETIC_* is synthetic.",
        "lead_source": LEAD, "region_km": REGION_KM,
        "counts": {"detections_total_in_pull": int(len(det)), "objects_total": int(len(objs)), "sources": int(len(src)),
                   "source_detections": int(dd["object_id"].isin(set(src.index)).sum()), "region_detections": int(len(region))},
        "files": {str(p.relative_to(out)).replace("\\", "/"): {"bytes": p.stat().st_size, "sha256": sha(p)} for p in files},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    total = sum(v["bytes"] for v in manifest["files"].values()) / 1e6
    print(f"demo_snapshot/: {len(files)} files, {total:.1f} MB; counts {manifest['counts']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
