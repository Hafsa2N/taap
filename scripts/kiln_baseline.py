"""Is 'near cropland' specific to kiln sites, or true of Odisha generally?

    python scripts/kiln_baseline.py      # needs data/reference/kiln_sites_landcover.csv

Compares WorldCover cropland share within 1 km of the OSM kiln sites against
  * 200 random points inside the Odisha boundary (statewide baseline)
  * 200 random points inside the same 0.5-degree cells as the kiln sites (local baseline;
    the mapped kilns are concentrated in two cells, which may be unusually agricultural)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
import requests
from shapely.geometry import Point, shape
from shapely.prepared import prep

from scripts.kiln_check import landcover
from src.config import ROOT

N = 200
SEED = 0
NOMINATIM = ("https://nominatim.openstreetmap.org/search?state=Odisha&country=India"
             "&polygon_geojson=1&polygon_threshold=0.002&format=json&limit=1")


def odisha_polygon():
    r = requests.get(NOMINATIM, headers={"User-Agent": "TAAP-research/0.1"}, timeout=120)
    r.raise_for_status()
    return shape(r.json()[0]["geojson"])


def sample_in(poly, n, rng, cells=None):
    P = prep(poly)
    w, s, e, nn = poly.bounds
    out = []
    while len(out) < n:
        if cells is None:
            lat, lon = rng.uniform(s, nn), rng.uniform(w, e)
        else:
            clat, clon = cells[rng.integers(len(cells))]
            lat, lon = clat + rng.uniform(-0.25, 0.25), clon + rng.uniform(-0.25, 0.25)
        if P.contains(Point(lon, lat)):
            out.append((lat, lon))
    return pd.DataFrame(out, columns=["lat", "lon"])


def summary(lc: pd.DataFrame, label: str) -> dict:
    crop = lc["cropland"] if "cropland" in lc else pd.Series(0.0, index=lc.index)
    dom = lc.drop(columns=["lat", "lon", "tile"]).idxmax(axis=1)
    return {"set": label, "n": len(lc), "median_cropland": crop.median(),
            "share_ge_25pct": (crop >= .25).mean(), "share_ge_50pct": (crop >= .5).mean(),
            "share_cropland_dominant": (dom == "cropland").mean()}


def main() -> int:
    ref = ROOT / "data" / "reference"
    kilns = pd.read_csv(ref / "kiln_sites_landcover.csv").fillna(0.0)
    rng = np.random.default_rng(SEED)
    poly = odisha_polygon()
    cells = sorted({(round(a * 2) / 2, round(b * 2) / 2) for a, b in zip(kilns["lat"], kilns["lon"])})
    state = landcover(sample_in(poly, N, rng)).fillna(0.0)
    local = landcover(sample_in(poly, N, rng, cells=cells)).fillna(0.0)
    t = pd.DataFrame([summary(kilns, "OSM kiln sites"), summary(state, "random, statewide"),
                      summary(local, "random, same 0.5-deg cells as kilns")])
    print(t.to_string(index=False, float_format=lambda v: f"{v:.2f}"))
    t.to_csv(ref / "kiln_cropland_baseline.csv", index=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
