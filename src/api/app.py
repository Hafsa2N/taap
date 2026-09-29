"""TAAP service: a FastAPI app over one snapshot directory.

Every endpoint computes from the snapshot with the same src/ modules the batch pipeline uses:
    ingest       src.ingest.normalise (read_raw, normalise, new_rows)
    objects      src.objects.associate / lifecycle   (association, lifecycle, resolution)
    observation  src.observe.posterior               (theta, credible interval, coverage)
    monitoring   src.eval.exp_a.verdict              (CHANGED / STABLE / UNCERTAIN, arm P vs count control)
Nothing is pre-rendered: verdicts, posteriors, rule traces and pipeline replays are computed per request.

Run:  python scripts/serve.py            (demo mode: demo_snapshot/)
Docs: http://127.0.0.1:8000/docs
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from src.api.store import Store
from src.config import ROOT
from src.eval.exp_a import BASE, CUR, verdict
from src.ingest.normalise import new_rows, normalise, read_raw
from src.objects.associate import associate, object_table
from src.objects.lifecycle import as_of, history, resolution_class
from src.observe.posterior import posterior

DATA = Path(os.environ.get("TAAP_DATA", ROOT / "demo_snapshot"))
STORE = Store(DATA)
IST = "Asia/Kolkata"
app = FastAPI(title="TAAP — Thermal Anomaly Attribution Prototype",
              description="Persistent thermal sources and an orbital observation ledger, computed from a frozen snapshot "
                          "of real NASA FIRMS data. No classifier is trained: no cause category or classification confidence "
                          "is produced.", version="0.1")
STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def clean(x):
    """JSON-safe conversion of numpy / pandas values."""
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(x) else round(float(x), 4)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, (pd.Timestamp,)):
        return x.isoformat()
    if x is pd.NA or x is None:
        return None
    if hasattr(x, "isoformat"):
        return x.isoformat()
    return x


def ist_date(t):
    return None if pd.isna(t) else str(pd.Timestamp(int(t), unit="s", tz="UTC").tz_convert(IST).date())


def eligible_mask(e: int) -> np.ndarray:
    return STORE.first_ix <= e - CUR - BASE + 1


def verdict_row(vp, vc, k):
    return {"P": vp["verdict"].iat[k], "p_drop": vp["p_drop"].iat[k], "coverage": vp["coverage"].iat[k],
            "quiet_share": vp["quiet_share"].iat[k], "C": vc["verdict"].iat[k],
            "count_current_30d": vc["cur_count"].iat[k], "count_baseline_90d": vc["base_count"].iat[k]}


def get_source(oid: int):
    if oid not in STORE.pos:
        raise HTTPException(404, f"source {oid} not in snapshot (persistent SOURCE objects only)")
    return STORE.sources.loc[oid]


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})   # never show a stale UI


@app.get("/api/health")
def health():
    return {"status": "ok", "data": str(DATA.name), "integrity": STORE.integrity}


@app.get("/api/meta")
def meta():
    c = STORE.cfg
    return clean({
        "snapshot": {"dir": DATA.name, "created_utc": STORE.manifest["created_utc"], "description": STORE.manifest["description"],
                     "counts": STORE.manifest["counts"], "integrity": STORE.integrity, "lead_source": STORE.manifest["lead_source"],
                     "region_km": STORE.manifest["region_km"]},
        "aoi": c["aoi"], "first_day": STORE.days[0], "last_day": STORE.days[-1], "satellites": STORE.sats,
        "viirs": ["NOAA20", "NOAA21", "SNPP"], "outage": ["2026-04-28", "2026-06-02"],
        "n_discrete": int((STORE.sources["resolution"] == "DISCRETE").sum()),
        "rules": {"source_min_days": c["lifecycle"]["source_min_days"], "source_min_span_days": c["lifecycle"]["source_min_span_days"],
                  "source_max_drift_m": c["lifecycle"]["source_max_drift_m"], "d_norm": c["association"]["d_norm_threshold"],
                  "eps": c["resolution"]["positional_noise_eps"], "X": c["resolution"]["complex_spread_x"],
                  "ambiguous_frac": c["resolution"]["ambiguous_frac"], "current_days": CUR, "baseline_days": BASE},
        "verdict_dates": [str(d) for d in pd.date_range(STORE.days[CUR + BASE], STORE.days[-1], freq="ME").date] + [str(STORE.days[-1])],
    })


@app.get("/api/density")
def density():
    return {"step": 0.05, "cells": STORE.density[STORE.density["n"] >= 3].to_numpy().tolist()}


@app.get("/api/sources")
def sources(as_of_date: str = Query(None, alias="as_of"), resolution: str | None = None):
    """All persistent sources with verdicts computed now for the 30 days ending `as_of`."""
    e = STORE.day_index(as_of_date or STORE.days[-1])
    t0 = time.perf_counter()
    vp, vc = verdict("P", STORE.armP, e), verdict("C", STORE.armC, e)
    ms = (time.perf_counter() - t0) * 1000
    el = eligible_mask(e)
    out = []
    for oid, r in STORE.sources.iterrows():
        if resolution and r["resolution"] != resolution:
            continue
        k = STORE.pos[oid]
        out.append({"id": oid, "tid": f"TO-{oid:05d}", "lat": r["lat"], "lon": r["lon"], "n_det": r["n_det"], "n_days": r["n_days"],
                    "resolution": r["resolution"], "attribution_excluded": r["attribution_excluded"],
                    "eligible": bool(el[k]), **(verdict_row(vp, vc, k) if el[k] else {"P": None, "C": None})})
    return clean({"as_of": str(STORE.days[e]), "compute_ms": ms, "n": len(out), "sources": out})


@app.get("/api/sources/{oid}")
def source(oid: int):
    """Source profile. Lifecycle and resolution are RE-COMPUTED here from the source's detections."""
    r = get_source(oid)
    d = STORE.sdet[STORE.sdet["object_id"] == oid].reset_index(drop=True)
    t0 = time.perf_counter()
    asg = d[["object_id", "n_candidates", "margin"]]
    h = history(d, asg, STORE.cfg)
    T = d["ts_utc"].max()
    o = as_of(h, T, STORE.cfg)
    tab = object_table(d, asg, eps=STORE.cfg["resolution"]["positional_noise_eps"])
    res = resolution_class(o, tab, STORE.cfg)
    ms = (time.perf_counter() - t0) * 1000
    lo = o.loc[oid]
    rc = STORE.cfg["lifecycle"]
    monthly = d.groupby(pd.to_datetime(d["date_ist"]).dt.strftime("%Y-%m")).size()
    live = {"state": lo["state"], "n_days": lo["n_days"], "drift_m": lo["drift_m"], "spread_norm": tab.at[oid, "spread_norm"],
            "frac_ambiguous": lo["frac_ambiguous"], "resolution": res.at[oid, "resolution"],
            "attribution_excluded": res.at[oid, "attribution_excluded"],
            "source_since": ist_date(lo["source_t"]), "event_since": ist_date(lo["event_t"])}
    frozen = {"resolution": r["resolution"], "n_days": r["n_days"], "source_since": ist_date(r["source_t"])}
    return clean({
        "id": oid, "tid": f"TO-{oid:05d}", "lat": lo["lat"], "lon": lo["lon"], "h3_r8": r["h3_r8"],
        "footprint_km2": r["median_footprint_km2"],
        "observations": {"n_detections": len(d), "n_days": lo["n_days"], "satellites": sorted(d["satellite"].unique()),
                         "first_seen": str(d["date_ist"].min()), "last_seen": str(d["date_ist"].max()),
                         "night_share": (d["daynight"] == "N").mean(), "median_frp_mw": d["frp"].median(),
                         "high_confidence_share": (d["confidence_class"] == "h").mean(),
                         "co_detected_within_60min_share": (d["n_confirming_sensors"] > 1).mean(),
                         "monthly": monthly.to_dict()},
        "lifecycle": live,
        "rule_trace": [
            {"rule": f">= {rc['source_min_days']} detection days", "value": lo["n_days"], "pass": bool(lo["n_days"] >= rc["source_min_days"])},
            {"rule": f">= {rc['source_min_span_days']}-day span", "value": f"{d['date_ist'].min()} to {d['date_ist'].max()}", "pass": True},
            {"rule": f"centroid drift <= {rc['source_max_drift_m']} m", "value": lo["drift_m"], "pass": bool(lo["drift_m"] <= rc["source_max_drift_m"])},
            {"rule": f"spread <= {STORE.cfg['resolution']['complex_spread_x']} pixel widths (else COMPLEX)", "value": tab.at[oid, "spread_norm"],
             "pass": bool(tab.at[oid, "spread_norm"] <= STORE.cfg["resolution"]["complex_spread_x"])},
            {"rule": f"ambiguous attachments < {STORE.cfg['resolution']['ambiguous_frac']:.0%} (else AMBIGUOUS)", "value": lo["frac_ambiguous"],
             "pass": bool(lo["frac_ambiguous"] < STORE.cfg["resolution"]["ambiguous_frac"])}],
        "context": {"nearest_gihs_km": r["gihs_km"], "nearest_wri_combustion_plant_km": r["wri_km"],
                    "cause_category": None, "cause_note": "not assigned — no classifier is trained"},
        "recomputed": {"ms": ms, "matches_frozen_snapshot": live["resolution"] == frozen["resolution"] and int(live["n_days"]) == int(frozen["n_days"]),
                       "frozen": frozen},
    })


@app.get("/api/sources/{oid}/verdicts")
def source_verdicts(oid: int):
    """Monthly verdicts (arm P vs count control), computed now."""
    get_source(oid)
    P1, C1 = STORE.one(STORE.armP, oid), STORE.one(STORE.armC, oid)
    k = STORE.pos[oid]
    out = []
    for d in meta()["verdict_dates"]:
        e = STORE.day_index(d)
        if not eligible_mask(e)[k]:
            continue
        out.append({"end": d, **verdict_row(verdict("P", P1, e), verdict("C", C1, e), 0)})
    return clean({"id": oid, "verdicts": out})


@app.get("/api/sources/{oid}/ledger")
def source_ledger(oid: int, start: str = "2026-03-15", end: str = "2026-07-15"):
    """Daily three-state ledger per satellite for a window, and the posterior over that window."""
    get_source(oid)
    L = STORE.ledger[STORE.ledger["object_id"] == oid].copy()
    L["d"] = pd.to_datetime(L["obs_date"])
    W = L[(L["d"] >= start) & (L["d"] <= end)]
    state = np.select([W["n_detected"] > 0, W["n_nodet_active"] > 0, W["n_nodet_quiet"] > 0, W["n_unobserved"] > 0],
                      ["PASS_DETECTED", "PASS_NO_DETECTION_ACTIVE", "PASS_NO_DETECTION_QUIET", "NO_PASS"], "NONE")
    days = [str(d) for d in pd.date_range(start, end, freq="D").date]
    bands = {s: ["NONE"] * len(days) for s in STORE.sats}
    di = {d: i for i, d in enumerate(days)}
    for s, d, st in zip(W["satellite"], W["d"].dt.strftime("%Y-%m-%d"), state):
        bands[s][di[d]] = st
    post = posterior(W).iloc[0] if len(W) else None
    totals = W[["n_detected", "n_nodet_active", "n_nodet_quiet", "n_unobserved"]].sum()
    by_sat = W.groupby("satellite")[["n_detected", "n_no_detection", "n_unobserved"]].sum().to_dict("index")
    return clean({"id": oid, "start": start, "end": end, "days": days, "bands": bands, "totals": totals.to_dict(), "by_satellite": by_sat,
                  "posterior": None if post is None else {k: post[k] for k in ("theta_mean", "theta_lo", "theta_hi", "coverage", "n_observed", "n_unobserved")},
                  "note": "NO_PASS slots are excluded from theta: 'we did not look' is never counted as 'nothing was there'."})


@app.get("/api/sources/{oid}/theta")
def source_theta(oid: int):
    """Monthly P(detected | a satellite passed) with a 90% credible interval (src.observe.posterior)."""
    get_source(oid)
    L = STORE.ledger[STORE.ledger["object_id"] == oid].copy()
    L["month"] = pd.to_datetime(L["obs_date"]).dt.strftime("%Y-%m")
    rows = []
    for m, g in L.groupby("month"):
        p = posterior(g.assign(object_id=oid)).iloc[0]
        rows.append({"month": m, "theta": p["theta_mean"], "lo": p["theta_lo"], "hi": p["theta_hi"], "coverage": p["coverage"]})
    return clean({"id": oid, "months": rows})


@app.get("/api/sources/{oid}/detections")
def source_detections(oid: int, limit: int = 50):
    get_source(oid)
    d = STORE.sdet[STORE.sdet["object_id"] == oid].sort_values("ts_utc", ascending=False).head(limit)
    cols = ["det_id", "ts_utc", "satellite", "latitude", "longitude", "frp", "bt_mir", "confidence_class", "daynight", "version_class"]
    return clean({"id": oid, "rows": d[cols].to_dict("records")})


@app.post("/api/pipeline/replay")
def replay(radius_km: float = 50.0):
    """Re-run association -> lifecycle -> resolution LIVE on the raw detections around the lead source,
    and compare with the frozen snapshot (reproducibility check)."""
    lead = STORE.sources.loc[STORE.manifest["lead_source"]]
    R = STORE.region
    from src.objects.associate import _haversine
    dist = _haversine(R["latitude"].to_numpy(), R["longitude"].to_numpy(), lead["lat"], lead["lon"]) / 1000
    d = R[dist <= min(radius_km, STORE.manifest["region_km"])].reset_index(drop=True)
    t = {}
    t0 = time.perf_counter(); a = associate(d, STORE.cfg["association"]["d_norm_threshold"], STORE.cfg["association"]["grid_m"]); t["associate_ms"] = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter(); h = history(d, a, STORE.cfg); o = as_of(h, d["ts_utc"].max(), STORE.cfg); t["lifecycle_ms"] = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter(); tab = object_table(d, a, eps=STORE.cfg["resolution"]["positional_noise_eps"]); o = o.join(resolution_class(o, tab, STORE.cfg)); t["resolution_ms"] = (time.perf_counter() - t0) * 1000
    states = o["state"].value_counts().to_dict()
    src = o[o["state"] == "SOURCE"]
    owner = STORE.det_owner.reindex(d["det_id"].to_numpy()).to_numpy()
    rows = []
    for oid, r in src.iterrows():
        mine = a["object_id"].to_numpy() == oid
        frozen_ids = pd.Series(owner[mine]).dropna()
        best = int(frozen_ids.mode().iat[0]) if len(frozen_ids) else None
        if best is not None:
            fz = set(STORE.sdet.loc[STORE.sdet["object_id"] == best, "det_id"]) & set(d["det_id"])
            me = set(d.loc[mine, "det_id"])
            jac = len(fz & me) / len(fz | me)
        else:
            jac = None
        rows.append({"replay_object": oid, "n_det": int(mine.sum()), "resolution": r["resolution"],
                     "frozen_source": best, "frozen_tid": None if best is None else f"TO-{best:05d}", "jaccard_vs_frozen": jac})
    rows.sort(key=lambda x: -x["n_det"])
    return clean({"radius_km": radius_km, "detections_in": len(d), "objects_out": len(o), "states": states,
                  "sources": rows, "timing": t, "lead": f"TO-{STORE.manifest['lead_source']:05d}",
                  "note": "Objects near the edge of the replay disc can differ from the full run (they lose neighbours outside it)."})


@app.get("/api/ingest/files")
def ingest_files():
    return {"files": [{"name": p.name, "synthetic": p.name.startswith("SYNTHETIC"), "bytes": p.stat().st_size}
                      for p in sorted(STORE.raw_dir.glob("*.csv"))]}


@app.post("/api/ingest")
def ingest(file: str):
    """Ingest one raw FIRMS CSV through the real normaliser. Idempotent: re-ingesting adds zero rows."""
    p = STORE.raw_dir / file
    if not p.exists() or p.parent != STORE.raw_dir:
        raise HTTPException(404, f"no such raw file: {file}")
    t0 = time.perf_counter()
    raw = read_raw([p])
    det, q = normalise(raw, STORE.cfg["normalise"], bbox=STORE.cfg["aoi"]["bbox"])
    new = new_rows(STORE.ingested, det)
    STORE.ingested = pd.concat([STORE.ingested, new[["det_id"]]], ignore_index=True)
    flags = det["qc_flags"].str.split(";").explode()
    flags = flags[flags != ""].value_counts().to_dict()
    return clean({"file": file, "synthetic": file.startswith("SYNTHETIC"), "rows_read": len(raw), "valid": len(det),
                  "quarantined": len(q), "quarantine_reasons": q["reason"].value_counts().to_dict() if len(q) else {},
                  "fields_nulled_row_kept": flags, "new_rows": len(new), "duplicates_skipped": len(det) - len(new),
                  "session_total": len(STORE.ingested), "ms": (time.perf_counter() - t0) * 1000,
                  "quarantine_sample": q.head(5)[["latitude", "longitude", "acq_date", "acq_time", "reason"]].to_dict("records") if len(q) else []})


@app.post("/api/ingest/reset")
def ingest_reset():
    STORE.ingested = pd.DataFrame(columns=["det_id"])
    return {"session_total": 0}


@app.get("/api/evidence")
def evidence():
    return STORE.evidence


@app.exception_handler(KeyError)
def key_error(_, exc):
    return JSONResponse(status_code=400, content={"detail": str(exc)})
