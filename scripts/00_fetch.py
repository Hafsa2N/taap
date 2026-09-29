"""Download FIRMS detections for the AOI. Resumable: re-run any number of times.

    python scripts/00_fetch.py            # fetch
    python scripts/00_fetch.py --plan     # show what would be fetched, download nothing
"""
import argparse
import os
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests
from dotenv import load_dotenv

from src.config import ROOT, load_config, resolve
from src.ingest import firms


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true", help="print the fetch plan and exit")
    args = ap.parse_args()

    cfg = load_config()
    fc = cfg["firms"]
    load_dotenv(ROOT / ".env")
    key = os.environ.get("FIRMS_MAP_KEY", "").strip()
    if not key:
        print("FIRMS_MAP_KEY not set. Copy .env.example to .env and paste your key.")
        return 2

    raw_dir = resolve(cfg, "raw")
    raw_dir.mkdir(parents=True, exist_ok=True)
    start, end = date.fromisoformat(cfg["dates"]["start"]), date.fromisoformat(cfg["dates"]["end"])
    bbox = cfg["aoi"]["bbox"]
    session = requests.Session()

    # 1. Which source covers which dates — asked of FIRMS, not assumed.
    r = session.get(f"{fc['base_url']}/api/data_availability/csv/{key}/all", timeout=fc["timeout_s"])
    try:
        if r.status_code != 200:
            raise firms.InvalidResponse(f"HTTP {r.status_code}: {r.text[:200]}")
        avail = firms.parse_availability(r.text)
    except firms.InvalidResponse as e:
        print(f"FAILED data_availability: {firms.redact(str(e), key)}")
        return 1
    resolve(cfg, "availability").write_text(r.text, encoding="utf-8")

    segments, warnings = firms.plan_segments(fc["families"], avail, start, end)
    print(f"AOI {cfg['aoi']['name']} bbox={bbox}  {start} .. {end}")
    for s in segments:
        n = len(firms.chunk_dates(s.start, s.end, fc["max_day_range"]))
        print(f"  {s.family:13s} {s.source:18s} {s.version_class:3s} {s.start} .. {s.end}  ({n} chunks)")
    for w in warnings:
        print(f"  WARNING {w}")
    if args.plan:
        return 0

    # 2. Fetch.
    manifest, total, failed = [], 0, 0
    for seg in segments:
        chunks = firms.chunk_dates(seg.start, seg.end, fc["max_day_range"])
        print(f"=== {seg.source} ({seg.version_class}) ===")
        counts = {"OK": 0, "EMPTY": 0, "SKIPPED": 0, "FAILED": 0}
        seg_rows = 0
        for d, days in chunks:
            out = firms.chunk_path(raw_dir, seg.source, d, days)
            url = firms.area_url(fc["base_url"], key, seg.source, bbox, days, d)
            try:
                status, _ = firms.fetch_chunk(session, url, out, key=key, retries=fc["retries"],
                                              timeout_s=fc["timeout_s"])
            except firms.InvalidResponse as e:
                counts["FAILED"] += 1
                failed += 1
                print(f"  FAILED {seg.source} {d} {days}d: {e}")
                if "invalid" in str(e).lower():
                    print("  -> looks like a bad MAP_KEY or bbox; stopping. Check .env and config.yaml.")
                    firms.write_manifest(manifest, resolve(cfg, "manifest"))
                    return 1
                continue
            counts[status] += 1
            entry = firms.manifest_entry(out, seg, d, days, status)
            manifest.append(entry)
            seg_rows += entry["rows"]
            if status != "SKIPPED":
                time.sleep(fc["request_sleep_s"])
        firms.write_manifest(manifest, resolve(cfg, "manifest"))   # checkpoint per segment
        total += seg_rows
        print(f"  {len(chunks)} chunks | {seg_rows:,} rows | new {counts['OK']} | empty {counts['EMPTY']}"
              f" | already had {counts['SKIPPED']} | failed {counts['FAILED']}")

    firms.write_manifest(manifest, resolve(cfg, "manifest"))
    print(f"TOTAL: {total:,} detections across {len(manifest)} files  ({failed} failed chunks)")
    if failed:
        print("Some chunks failed. Re-run this script; completed chunks are skipped.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
