"""Normalise + corroborate everything in data/raw and write docs/audit_note.md.

    python scripts/01_audit.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd

from src.audit.report import run_audit
from src.config import load_config, resolve
from src.ingest.normalise import normalise, read_raw


def main() -> int:
    cfg = load_config()
    raw_dir = resolve(cfg, "raw")
    files = sorted(raw_dir.glob("*.csv"))
    if not files:
        print(f"No CSVs in {raw_dir}. Run scripts/00_fetch.py first.")
        return 2
    mpath = resolve(cfg, "manifest")
    manifest = pd.read_csv(mpath) if mpath.exists() else None

    print(f"reading {len(files)} files ...")
    det, quarantine = normalise(read_raw(files), cfg["normalise"], bbox=cfg["aoi"]["bbox"])
    print(f"{len(det):,} valid detections, {len(quarantine):,} quarantined")

    note, res, det = run_audit(det, quarantine, cfg, manifest)

    interim, qdir = resolve(cfg, "interim"), resolve(cfg, "quarantine")
    interim.mkdir(parents=True, exist_ok=True)
    qdir.mkdir(parents=True, exist_ok=True)
    det.to_parquet(interim / "detections.parquet", index=False)
    quarantine.astype(str).to_parquet(qdir / "quarantine.parquet", index=False)

    out = resolve(cfg, "audit_note")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(note, encoding="utf-8")
    print(f"wrote {out.relative_to(out.parents[1])}")
    g = res["gate"]
    print("GATE: PASS" if g["pass"] else "GATE: NO-GO - " + "; ".join(g["reasons"]))
    return 0 if g["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
