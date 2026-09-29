"""Count OSM brick-kiln sites in the AOI and measure land cover around them.

    python scripts/kiln_check.py

Land cover comes from ESA WorldCover 2021 v200 (10 m), read as small windows from the
public cloud-optimised GeoTIFFs, so land cover does not depend on OSM mapping effort.
"""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
import rasterio
import requests
from rasterio.windows import from_bounds

from src.config import ROOT, load_config

OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
            "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]
WORLDCOVER = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
              "ESA_WorldCover_10m_2021_v200_{tile}_Map.tif")
CLASSES = {10: "tree", 20: "shrub", 30: "grass", 40: "cropland", 50: "built", 60: "bare",
           70: "snow", 80: "water", 90: "wetland", 95: "mangrove", 100: "moss"}
BUFFER_M = 1000
MERGE_M = 300

TAGS = ['nwr["man_made"="kiln"]', 'nwr["man_made"="works"]', 'nwr["industrial"="brickworks"]',
        'nwr["industrial"="brickyard"]', 'nwr["craft"="brick"]', 'nwr["product"~"brick",i]']


def query(scope: str) -> tuple[list, str]:
    body = "\n".join(f"  {t}{scope};" for t in TAGS)
    q = f"[out:json][timeout:300];\n{{area}}(\n{body}\n);\nout tags center;"
    if scope == "(area.od)":
        q = q.replace("{area}", 'area["boundary"="administrative"]["admin_level"="4"]["name:en"="Odisha"]->.od;\n')
    else:
        q = q.replace("{area}", "")
    last = None
    for attempt in range(2):
        for url in OVERPASS:                       # public servers are often busy: retry, then mirror
            try:
                r = requests.post(url, data={"data": q}, timeout=400, headers={"User-Agent": "TAAP-research/0.1"})
                r.raise_for_status()
                j = r.json()
                return j["elements"], j["osm3s"]["timestamp_osm_base"]
            except Exception as e:
                last = e
                print(f"  overpass {url.split('/')[2]} failed: {str(e)[:80]}")
        time.sleep(30)
    raise last


def is_brick(t: dict) -> bool:
    # No free-text "bhatta" match: in Odia place names it hits villages and buildings (Aryabhatta).
    return bool(t.get("man_made") == "kiln" or t.get("industrial") in ("brickworks", "brickyard")
                or t.get("craft") == "brick" or re.search("brick", t.get("product", ""), re.I))


def sites(els: list) -> pd.DataFrame:
    b = [e for e in els if is_brick(e.get("tags", {}))]
    P = np.array([[(e.get("center") or e)["lat"], (e.get("center") or e)["lon"]] for e in b])
    parent = list(range(len(P)))

    def find(i):
        while parent[i] != i:
            i = parent[i]
        return i
    for i in range(len(P)):
        for j in range(i + 1, len(P)):
            dy = (P[i, 0] - P[j, 0]) * 111_320
            dx = (P[i, 1] - P[j, 1]) * 111_320 * np.cos(np.radians(P[i, 0]))
            if np.hypot(dx, dy) < MERGE_M:
                parent[find(j)] = find(i)
    df = pd.DataFrame(P, columns=["lat", "lon"]).assign(site=[find(i) for i in range(len(P))])
    return df.groupby("site")[["lat", "lon"]].mean().reset_index(drop=True)


def tile_of(lat: float, lon: float) -> str:
    la, lo = int(np.floor(lat / 3) * 3), int(np.floor(lon / 3) * 3)
    return f"{'N' if la >= 0 else 'S'}{abs(la):02d}{'E' if lo >= 0 else 'W'}{abs(lo):03d}"


def landcover(s: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for tile, g in s.groupby(s.apply(lambda r: tile_of(r.lat, r.lon), axis=1)):
        with rasterio.open(WORLDCOVER.format(tile=tile)) as src:
            for r in g.itertuples():
                dlat = BUFFER_M / 111_320
                dlon = dlat / np.cos(np.radians(r.lat))
                w = from_bounds(r.lon - dlon, r.lat - dlat, r.lon + dlon, r.lat + dlat, src.transform)
                a = src.read(1, window=w)
                yy, xx = np.mgrid[0:a.shape[0], 0:a.shape[1]]
                cy, cx = (a.shape[0] - 1) / 2, (a.shape[1] - 1) / 2
                a = a[(yy - cy) ** 2 + (xx - cx) ** 2 <= min(cy, cx) ** 2]   # circular buffer
                fr = {CLASSES.get(k, str(k)): (a == k).mean() for k in np.unique(a) if k}
                rows.append({"lat": r.lat, "lon": r.lon, "tile": tile, **fr})
    return pd.DataFrame(rows).fillna(0.0)


def main() -> int:
    cfg = load_config()
    w, s, e, n = cfg["aoi"]["bbox"]
    out = {}
    for label, scope in (("bbox", f"({s},{w},{n},{e})"), ("odisha", "(area.od)")):
        els, ts = query(scope)
        st = sites(els)
        out[label] = {"elements": els, "sites": st, "osm_ts": ts,
                      "kiln": sum(e["tags"].get("man_made") == "kiln" for e in els),
                      "works": sum(e["tags"].get("man_made") == "works" for e in els),
                      "brick_features": sum(is_brick(e["tags"]) for e in els)}
        print(f"[{label}] OSM {ts}: man_made=kiln {out[label]['kiln']}, man_made=works {out[label]['works']}, "
              f"brick features {out[label]['brick_features']} -> {len(st)} distinct sites ({MERGE_M} m merge)")

    lc = landcover(out["odisha"]["sites"])
    crop = lc.get("cropland", pd.Series(0.0, index=lc.index))
    print(f"\nWorldCover 2021 within {BUFFER_M} m of each Odisha site (n={len(lc)}):")
    print(f"  median cropland fraction {crop.median():.2f}; sites with >=25% cropland: {(crop >= .25).sum()}"
          f"; >=50%: {(crop >= .5).sum()}")
    print(f"  dominant class counts: {lc.drop(columns=['lat', 'lon', 'tile']).idxmax(axis=1).value_counts().to_dict()}")
    dest = ROOT / "data" / "reference"
    dest.mkdir(parents=True, exist_ok=True)
    lc.to_csv(dest / "kiln_sites_landcover.csv", index=False)
    json.dump({k: {"osm_ts": v["osm_ts"], "elements": v["elements"]} for k, v in out.items()},
              open(dest / "kiln_osm.json", "w", encoding="utf-8"))
    print(f"  wrote {dest / 'kiln_sites_landcover.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
