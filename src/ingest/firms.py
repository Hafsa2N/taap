"""FIRMS area-API download: availability-aware, chunked, resumable, checksummed.

Facts this module relies on (from the FIRMS API docs, checked 2026-09-28):
  * DAY_RANGE is 1..5 per request.
  * SP (standard/science) and NRT (near-real-time) are separate sources.
  * MODIS_SP / MODIS_NRT contain both Terra and Aqua; there is no NOAA-21 SP source.

SP is preferred wherever it exists; NRT only fills dates after SP ends. Every
chunk records which source (and so which processing path) produced it, so the
audit can find the SP/NRT boundary instead of it being invisible.
"""
from __future__ import annotations

import csv
import hashlib
import io
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

EXPECTED_FIRST_COLUMN = "latitude"


class InvalidResponse(Exception):
    """FIRMS returned something that is not a detection CSV (bad key, bad bbox, error page)."""


@dataclass(frozen=True)
class Segment:
    family: str
    source: str
    version_class: str      # "SP" or "NRT"
    start: date
    end: date


def redact(text: str, key: str) -> str:
    return text.replace(key, "<MAP_KEY>") if key else text


# ---------------------------------------------------------------- availability

def parse_availability(text: str) -> dict[str, tuple[date, date]]:
    """Parse /api/data_availability/csv/<key>/all into {source: (min_date, max_date)}."""
    rows = list(csv.DictReader(io.StringIO(text.strip())))
    if not rows:
        raise InvalidResponse(f"empty availability response: {text[:200]!r}")
    cols = {c.lower(): c for c in rows[0]}
    id_col = cols.get("data_id") or next((c for k, c in cols.items() if "id" in k), None)
    lo_col, hi_col = cols.get("min_date"), cols.get("max_date")
    if not (id_col and lo_col and hi_col):
        raise InvalidResponse(f"unexpected availability columns {list(rows[0])}: {text[:200]!r}")
    out = {}
    for r in rows:
        out[r[id_col].strip()] = (date.fromisoformat(r[lo_col].strip()[:10]),
                                  date.fromisoformat(r[hi_col].strip()[:10]))
    return out


def plan_segments(families: dict, avail: dict[str, tuple[date, date]],
                  start: date, end: date) -> tuple[list[Segment], list[str]]:
    """Decide which source covers which dates. Returns (segments, warnings).

    Warnings name every date range inside [start, end] that no source covers —
    those are holes the audit and the observation ledger must know about.
    """
    segments, warnings = [], []
    for fam, srcs in families.items():
        covered_to = start - timedelta(days=1)
        for vclass in ("SP", "NRT"):
            src = srcs.get(vclass.lower())
            if not src:
                continue
            if src not in avail:
                warnings.append(f"{fam}: source {src} not listed by data_availability")
                continue
            lo, hi = avail[src]
            s = max(start, lo, covered_to + timedelta(days=1))
            e = min(end, hi)
            if s > e:
                continue
            if s > covered_to + timedelta(days=1):
                warnings.append(f"{fam}: no data {covered_to + timedelta(days=1)} .. "
                                f"{s - timedelta(days=1)} (before {src} starts)")
            segments.append(Segment(fam, src, vclass, s, e))
            covered_to = e
        if covered_to < end:
            warnings.append(f"{fam}: no data {covered_to + timedelta(days=1)} .. {end}")
    return segments, warnings


def chunk_dates(start: date, end: date, max_days: int) -> list[tuple[date, int]]:
    out, cur = [], start
    while cur <= end:
        days = min(max_days, (end - cur).days + 1)
        out.append((cur, days))
        cur += timedelta(days=days)
    return out


# -------------------------------------------------------------------- download

def classify_response(text: str) -> tuple[str, int]:
    """Return ("OK" | "EMPTY", n_rows). Raise InvalidResponse otherwise.

    A header-only CSV is a legitimate EMPTY chunk (quiet period), NOT a failure.
    Treating it as failure would retry it forever and never mark it done.
    """
    body = text.lstrip("﻿").strip()
    first = body.split("\n", 1)[0].strip().lower()
    if not first.startswith(EXPECTED_FIRST_COLUMN):
        raise InvalidResponse(body[:200])
    n = max(len([ln for ln in body.split("\n") if ln.strip()]) - 1, 0)
    return ("EMPTY" if n == 0 else "OK"), n


def chunk_path(raw_dir: Path, source: str, d: date, days: int) -> Path:
    return raw_dir / f"{source}_{d:%Y%m%d}_{days}d.csv"


def area_url(base: str, key: str, source: str, bbox, days: int, d: date) -> str:
    area = ",".join(f"{v:g}" for v in bbox)
    return f"{base}/api/area/csv/{key}/{source}/{area}/{days}/{d:%Y-%m-%d}"


def fetch_chunk(session, url: str, out: Path, *, key: str, retries: int, timeout_s: float,
                sleep=time.sleep) -> tuple[str, int]:
    """Download one chunk atomically. Returns (status, rows). Existing file => SKIPPED."""
    if out.exists():
        return "SKIPPED", -1
    last = None
    for attempt in range(retries):
        try:
            r = session.get(url, timeout=timeout_s)
            text = r.text
            if r.status_code != 200:
                raise InvalidResponse(f"HTTP {r.status_code}: {text[:200]}")
            status, n = classify_response(text)
            tmp = out.with_suffix(".tmp")
            tmp.write_text(text, encoding="utf-8", newline="")
            tmp.replace(out)                       # atomic: never a half-written chunk
            return status, n
        except InvalidResponse as e:
            last = e
            # An "Invalid MAP_KEY"/bad-area message will not fix itself; do not hammer.
            if "invalid" in str(e).lower():
                break
        except Exception as e:                     # network errors: back off and retry
            last = e
        if attempt < retries - 1:
            sleep(2 ** (attempt + 2))
    raise InvalidResponse(redact(str(last), key))


# -------------------------------------------------------------------- manifest

MANIFEST_COLUMNS = ["file", "source", "version_class", "family", "start", "days",
                    "rows", "status", "bytes", "sha256", "fetched_utc"]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def write_manifest(entries: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_COLUMNS)
        w.writeheader()
        for e in sorted(entries, key=lambda e: e["file"]):
            w.writerow({k: e.get(k, "") for k in MANIFEST_COLUMNS})
    tmp.replace(path)


def manifest_entry(p: Path, seg: Segment, d: date, days: int, status: str) -> dict:
    text = p.read_text(encoding="utf-8")
    _, n = classify_response(text)
    return {
        "file": p.name, "source": seg.source, "version_class": seg.version_class,
        "family": seg.family, "start": d.isoformat(), "days": days, "rows": n,
        "status": status if status != "SKIPPED" else ("EMPTY" if n == 0 else "OK"),
        "bytes": p.stat().st_size, "sha256": sha256_file(p),
        "fetched_utc": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
    }
