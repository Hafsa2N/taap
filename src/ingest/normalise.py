"""Harmonise raw FIRMS CSVs (MODIS + VIIRS, SP + NRT) into one detection schema.

Design choices, and why:
  * MODIS band 21 / 31 and VIIRS I4 / I5 are stored as `bt_mir` / `bt_tir`, NOT
    renamed to `bright_ti4`. They are different sensors with different
    footprints and saturation points; a shared name would invite applying VIIRS
    thresholds to MODIS.
  * `saturation_state` is VIIRS-only. MODIS rows get NOT_APPLICABLE.
  * Bad field values are nulled and flagged in `qc_flags`; the row is kept.
    Rows with no usable location or time cannot be used at all and go to
    quarantine with a reason.
  * `ts_ist` is a real Asia/Kolkata timestamp (tz_convert), not UTC + 5:30 still
    labelled UTC.
  * `det_id` is a content hash, so ingesting the same file twice adds zero rows.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import numpy as np
import pandas as pd

IST = "Asia/Kolkata"
# Optional "SYNTHETIC_<tag>_" prefix marks labelled test copies (e.g. the quarantine demo file).
FILE_RE = re.compile(r"^(?:SYNTHETIC_[a-z]+_)?(?P<source>[A-Z0-9_]+?)_(?P<date>\d{8})_(?P<days>\d+)d\.csv$")

VIIRS_SAT_BY_SOURCE = {"VIIRS_SNPP": "SNPP", "VIIRS_NOAA20": "NOAA20", "VIIRS_NOAA21": "NOAA21"}
MODIS_SAT = {"t": "TERRA", "terra": "TERRA", "a": "AQUA", "aqua": "AQUA"}
VIIRS_CONF = {"l": "l", "low": "l", "n": "n", "nominal": "n", "h": "h", "high": "h"}

SCHEMA = [
    "det_id", "source", "version_class", "version", "sensor_family", "satellite",
    "latitude", "longitude", "ts_utc", "ts_ist", "date_ist", "hour_ist", "daynight",
    "bt_mir", "bt_tir", "bt_diff", "frp", "scan", "track", "footprint_km2",
    "confidence_raw", "confidence_class", "fire_type", "saturation_state",
    "qc_flags", "file",
]


def source_of(filename: str) -> str:
    m = FILE_RE.match(filename)
    if not m:
        raise ValueError(f"unrecognised raw file name: {filename}")
    return m["source"]


def read_raw(paths: list[Path]) -> pd.DataFrame:
    frames = []
    for p in paths:
        df = pd.read_csv(p, dtype=str, keep_default_na=False, na_values=[""])
        df.columns = [c.strip().lower() for c in df.columns]
        df["source"] = source_of(p.name)
        df["file"] = p.name
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, ignore_index=True, sort=False)


def _num(df: pd.DataFrame, col: str) -> pd.Series:
    if col not in df:
        return pd.Series(np.nan, index=df.index, dtype="float64")
    return pd.to_numeric(df[col], errors="coerce")


def _str(df: pd.DataFrame, col: str) -> pd.Series:
    if col not in df:
        return pd.Series(pd.NA, index=df.index, dtype="string")
    return df[col].astype("string").str.strip()


def saturation_state(bt_mir, bt_tir, is_viirs, cfg: dict) -> np.ndarray:
    sat, hi, fold = cfg["viirs_i4_saturated_k"], cfg["viirs_i5_high_k"], cfg["viirs_foldover_dbt_k"]
    mir, tir = np.asarray(bt_mir, float), np.asarray(bt_tir, float)
    d = mir - tir
    out = np.full(mir.shape, "NOMINAL", dtype=object)
    missing = np.isnan(mir) | np.isnan(tir)
    out[d < 0] = "ANOMALOUS"
    out[mir >= sat] = "SATURATED"
    out[(mir < hi) & (tir > hi) & (d < fold)] = "FOLDOVER_SUSPECTED"
    out[missing] = "ANOMALOUS"
    out[~np.asarray(is_viirs, bool)] = "NOT_APPLICABLE"
    return out


def normalise(raw: pd.DataFrame, cfg: dict, bbox=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (detections, quarantine). `cfg` is the `normalise` config section."""
    if raw.empty:
        return pd.DataFrame(columns=SCHEMA), pd.DataFrame(columns=["reason", "file"])
    df = raw.copy()
    src = df["source"].astype(str)
    out = pd.DataFrame(index=df.index)

    is_viirs = src.str.startswith("VIIRS").to_numpy()
    out["source"] = src
    out["version_class"] = np.where(src.str.endswith("_SP"), "SP",
                                    np.where(src.str.endswith("_NRT"), "NRT", "UNKNOWN"))
    out["version"] = _str(df, "version")
    out["sensor_family"] = np.where(is_viirs, "VIIRS", "MODIS")

    family = src.str.replace(r"_(SP|NRT)$", "", regex=True)
    modis_sat = _str(df, "satellite").str.lower().map(MODIS_SAT)
    out["satellite"] = np.where(is_viirs, family.map(VIIRS_SAT_BY_SOURCE), modis_sat)
    out["satellite"] = out["satellite"].fillna("UNKNOWN")

    out["latitude"] = _num(df, "latitude")
    out["longitude"] = _num(df, "longitude")

    # --- time. acq_time is HHMM, possibly without leading zeros ("752").
    t = _str(df, "acq_time").str.replace(":", "", regex=False).str.zfill(4)
    out["ts_utc"] = pd.to_datetime(_str(df, "acq_date") + " " + t, format="%Y-%m-%d %H%M",
                                   utc=True, errors="coerce")
    out["ts_ist"] = out["ts_utc"].dt.tz_convert(IST)
    out["date_ist"] = out["ts_ist"].dt.date
    out["hour_ist"] = out["ts_ist"].dt.hour + out["ts_ist"].dt.minute / 60.0
    out["daynight"] = _str(df, "daynight").str.upper()

    # --- radiometry. Null bad values, keep the row, record why.
    mir = _num(df, "bright_ti4").where(is_viirs, _num(df, "brightness"))
    tir = _num(df, "bright_ti5").where(is_viirs, _num(df, "bright_t31"))
    frp = _num(df, "frp")
    flags = pd.Series("", index=df.index, dtype=object)

    def null_where(s: pd.Series, bad: pd.Series, name: str) -> pd.Series:
        nonlocal flags
        flags = flags.where(~bad, flags + name + ";")
        return s.mask(bad)

    bt_lo, bt_hi = cfg["bt_min_k"], cfg["bt_max_k"]
    mir = null_where(mir, mir.notna() & ((mir < bt_lo) | (mir > bt_hi)), "bt_mir_range")
    tir = null_where(tir, tir.notna() & ((tir < bt_lo) | (tir > bt_hi)), "bt_tir_range")
    frp = null_where(frp, frp.notna() & ((frp < cfg["frp_min"]) | (frp > cfg["frp_max"])), "frp_range")
    out["bt_mir"], out["bt_tir"], out["frp"] = mir, tir, frp
    out["bt_diff"] = mir - tir

    out["scan"], out["track"] = _num(df, "scan"), _num(df, "track")
    bad_geom = ~((out["scan"] > 0) & (out["track"] > 0))
    out["scan"] = null_where(out["scan"], bad_geom & out["scan"].notna(), "scan_track")
    out["footprint_km2"] = out["scan"] * out["track"]

    # --- confidence. VIIRS categorical, MODIS 0-100.
    conf_raw = _str(df, "confidence")
    conf_num = pd.to_numeric(conf_raw, errors="coerce")
    modis_cls = pd.Series(pd.NA, index=df.index, dtype="string")
    modis_cls[conf_num.notna()] = "l"
    modis_cls[conf_num >= cfg["modis_conf_nominal_min"]] = "n"
    modis_cls[conf_num >= cfg["modis_conf_high_min"]] = "h"
    viirs_cls = conf_raw.str.lower().map(VIIRS_CONF).astype("string")
    out["confidence_raw"] = conf_raw
    out["confidence_class"] = viirs_cls.where(is_viirs, modis_cls)

    out["fire_type"] = pd.to_numeric(_str(df, "type"), errors="coerce").astype("Int64")
    out["saturation_state"] = saturation_state(mir, tir, is_viirs, cfg)
    out["qc_flags"] = flags
    out["file"] = df["file"]

    # --- quarantine: rows that cannot be placed in space or time.
    reason = pd.Series("", index=df.index, dtype=object)
    reason[out["ts_utc"].isna()] += "bad_timestamp;"
    bad_ll = ~out["latitude"].between(-90, 90) | ~out["longitude"].between(-180, 180)
    reason[bad_ll] += "bad_latlon;"
    if bbox is not None:
        w, s, e, n = bbox
        outside = ~bad_ll & ~(out["longitude"].between(w, e) & out["latitude"].between(s, n))
        reason[outside] += "outside_bbox;"
    reason[out["satellite"] == "UNKNOWN"] += "unknown_satellite;"
    q = reason != ""
    quarantine = raw.loc[q].copy()
    quarantine["reason"] = reason[q]

    good = out.loc[~q].copy()
    good["det_id"] = _det_ids(good)
    good = good.drop_duplicates("det_id", keep="first")
    return good[SCHEMA].reset_index(drop=True), quarantine.reset_index(drop=True)


def _det_ids(df: pd.DataFrame) -> pd.Series:
    """Identity = satellite + position + acquisition time: what the detection IS, not what it measured.

    Radiometry (brightness, FRP) is deliberately excluded: a re-delivered copy of the same pixel with a
    corrupted or re-processed value must be recognised as the same detection, not ingested as a new one.
    """
    parts = zip(df["satellite"], df["latitude"].round(5), df["longitude"].round(5),
                df["ts_utc"].dt.strftime("%Y-%m-%dT%H:%M"))
    keys = ["|".join("NA" if pd.isna(v) else str(v) for v in p) for p in parts]
    return pd.Series([hashlib.sha1(k.encode()).hexdigest()[:16] for k in keys], index=df.index)


def new_rows(existing: pd.DataFrame, incoming: pd.DataFrame) -> pd.DataFrame:
    """Rows of `incoming` not already present. Re-ingesting a file yields zero rows."""
    if existing is None or existing.empty:
        return incoming
    return incoming[~incoming["det_id"].isin(set(existing["det_id"]))]
