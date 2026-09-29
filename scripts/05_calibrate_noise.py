"""Measure positional noise eps and the COMPLEX threshold X from single-source reference objects.

    python scripts/05_calibrate_noise.py

Rules are fixed in docs/prereg_phase4_opportunity.md §5 and Addendum 1. This script does not
write config; it reports. Setting config is a separate, visible step.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
import shapefile
from shapely.geometry import shape

from src.audit.checks import _md
from src.config import ROOT, load_config, resolve
from src.objects.associate import MIN_FOOTPRINT_KM2, _haversine

GIHS = (ROOT / "data/reference/gihs/Global Remote Industrial Heat Sources DatasetV3.0_20240126/"
        "Global Remote Industrial Heat Sources Dataset/Global Remote Industrial Heat Sources Dataset")
WRI = ROOT / "data/reference/wri/global_power_plant_database.csv"
COMBUSTION = {"Coal", "Gas", "Oil", "Biomass", "Waste", "Petcoke", "Cogeneration"}
MIN_VIIRS_DETS, MATCH_M, ISOLATION_M, MIN_REF = 20, 1000, 2000, 20


def gihs_points(bbox):
    r = shapefile.Reader(str(GIHS))
    w, s, e, n = bbox
    pts = []
    for sr in r.iterShapeRecords():
        c = shape(sr.shape.__geo_interface__).centroid
        if w <= c.x <= e and s <= c.y <= n:
            pts.append((c.y, c.x))
    return pd.DataFrame(pts, columns=["lat", "lon"])


def wri_points(bbox):
    df = pd.read_csv(WRI, low_memory=False)
    w, s, e, n = bbox
    df = df[df["latitude"].between(s, n) & df["longitude"].between(w, e) & df["primary_fuel"].isin(COMBUSTION)]
    return df.rename(columns={"latitude": "lat", "longitude": "lon"})[["lat", "lon", "name", "primary_fuel"]]


def match(src: pd.DataFrame, ref: pd.DataFrame) -> pd.Series:
    """One-to-one isolated matches: object_id -> ref index."""
    D = _haversine(src["lat"].to_numpy()[:, None], src["lon"].to_numpy()[:, None],
                   ref["lat"].to_numpy()[None, :], ref["lon"].to_numpy()[None, :])
    out = {}
    for i, oid in enumerate(src.index):
        near = np.flatnonzero(D[i] <= MATCH_M)
        if len(near) != 1 or (D[i] <= ISOLATION_M).sum() != 1:
            continue                                            # needs exactly one ref within 1 km, none other within 2 km
        j = near[0]
        if (D[:, j] <= MATCH_M).sum() != 1 or (D[:, j] <= ISOLATION_M).sum() != 1:
            continue                                            # that ref must see only this object within 1 and 2 km
        out[oid] = ref.index[j]
    return pd.Series(out, dtype=object)


def estimate(ids, objs, det, a):
    d = det.loc[a["object_id"].isin(ids).to_numpy() & (det["sensor_family"] == "VIIRS").to_numpy()].copy()
    d["object_id"] = a.loc[d.index, "object_id"].to_numpy()
    d = d.join(objs[["lat", "lon"]].rename(columns={"lat": "clat", "lon": "clon"}), on="object_id")
    fp = d["footprint_km2"].fillna(0.5).clip(lower=MIN_FOOTPRINT_KM2)
    resid = _haversine(d["latitude"], d["longitude"], d["clat"], d["clon"]) / np.sqrt(fp * 1e6)
    viirs_spread = np.sqrt((resid ** 2).groupby(d["object_id"]).mean())
    return {
        "objects": len(ids), "viirs_detections": len(d),
        "eps_p90_resid": float(np.quantile(resid, 0.9)),
        "resid_p50": float(np.quantile(resid, 0.5)),
        "X_p95_spread_norm": float(objs.loc[ids, "spread_norm"].quantile(0.95)),
        "spread_norm_p50": float(objs.loc[ids, "spread_norm"].median()),
        "X_variant_viirs_only_p95": float(viirs_spread.quantile(0.95)),
    }


def main() -> int:
    cfg = load_config()
    det = pd.read_parquet(resolve(cfg, "interim") / "detections.parquet").reset_index(drop=True)
    proc = ROOT / "data" / "processed"
    a = pd.read_parquet(proc / "assignments.parquet")
    objs = pd.read_parquet(proc / "objects.parquet").set_index("object_id")
    nv = det["sensor_family"].eq("VIIRS").groupby(a["object_id"].to_numpy()).sum()
    src = objs[(objs["state"] == "SOURCE")]
    src = src[nv.reindex(src.index).fillna(0) >= MIN_VIIRS_DETS]

    g, w = gihs_points(cfg["aoi"]["bbox"]), wri_points(cfg["aoi"]["bbox"])
    mg, mw = match(src, g), match(src, w)
    print(f"GIHS centroids in bbox {len(g)}; WRI combustion plants {len(w)}; eligible SOURCE {len(src)}")
    print(f"one-to-one isolated matches: GIHS {len(mg)}, WRI {len(mw)}")
    rows = {}
    for name, m in (("GIHS (primary)", mg), ("WRI coal (secondary)", mw)):
        if len(m):
            rows[name] = estimate(list(m.index), objs, det, a)
    res = pd.DataFrame(rows).T
    print(res.round(3).to_string())

    margin = a["margin"].to_numpy()
    live = objs[objs["state"] != "EXPIRED"]
    impl = []
    for name, r in res.iterrows():
        eps, X = r["eps_p90_resid"], r["X_p95_spread_norm"]
        impl.append({"estimate": name, "eps": eps, "X": X,
                     "% detections ambiguous (d2-d1 < 2 eps)": 100 * np.nansum(margin < 2 * eps) / len(a),
                     "% live objects spread > X": 100 * (live["spread_norm"] > X).mean(),
                     "% SOURCE spread > X": 100 * (objs.loc[objs["state"] == "SOURCE", "spread_norm"] > X).mean()})
    impl = pd.DataFrame(impl).set_index("estimate")
    print(impl.round(3).to_string())

    ok = "GIHS (primary)" in res.index and res.at["GIHS (primary)", "objects"] >= MIN_REF
    L = ["# Positional-noise calibration (eps, X)", "",
         "Rules: `prereg_phase4_opportunity.md` §5 and Addendum 1, fixed before this run.", "",
         f"**[DATA]** GIHS centroids in bbox: {len(g)}; WRI combustion plants: {len(w)}; SOURCE objects with >= "
         f"{MIN_VIIRS_DETS} VIIRS detections: {len(src)}. One-to-one isolated matches: **GIHS {len(mg)}**, WRI {len(mw)}.", "",
         "**[DATA]** Estimates (normalised residual = distance from the object's weighted centroid / sqrt(own footprint)):",
         "", _md(res), "", "**[DATA]** What each estimate implies at d_norm 3.0:", "", _md(impl), "",
         f"**Pre-registered floor check:** eps from pixel-centre reporting alone is ~0.38 mean / 0.71 max footprint "
         f"widths.", "",
         ("**Outcome:** GIHS has >= 20 reference objects, so eps and X are set from the GIHS row."
          if ok else f"**Outcome:** fewer than {MIN_REF} GIHS reference objects; eps and X stay null (UNCALIBRATED)."), "",
         "**Scope:** these describe strong persistent sources, the population GIHS finds. The direction of any bias "
         "relative to a typical object is unknown; no bound is claimed. GIHS is used here to measure sensor noise, "
         "and later as a weak-label source: reuse of a source, not of labels."]
    (ROOT / "docs" / "calibration_eps_x.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote docs/calibration_eps_x.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
