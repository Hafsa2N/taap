"""Data store for the TAAP service: loads ONE snapshot directory (see scripts/make_snapshot.py).

Demo mode and full mode differ only in which directory is passed here; every computation in
src/api/app.py runs the same src/ modules either way.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.config import load_config
from src.eval.exp_a import cube

MODIS = ("AQUA", "TERRA")


class Store:
    def __init__(self, root: Path | str, verify: bool = True):
        self.root = Path(root)
        self.manifest = json.loads((self.root / "manifest.json").read_text(encoding="utf-8"))
        self.integrity = self._verify() if verify else {"checked": False}
        self.cfg = load_config(self.root / "config.yaml")
        self.sources = pd.read_parquet(self.root / "sources.parquet").set_index("object_id")
        self.sdet = pd.read_parquet(self.root / "source_detections.parquet")
        self.region = pd.read_parquet(self.root / "region_detections.parquet")
        self.ledger = pd.read_parquet(self.root / "ledger.parquet")
        self.density = pd.read_parquet(self.root / "density.parquet")
        self.evidence = json.loads((self.root / "evidence.json").read_text(encoding="utf-8"))
        self.raw_dir = self.root / "raw"

        self.ids = list(self.sources.index)
        self.pos = {oid: k for k, oid in enumerate(self.ids)}
        start = min(pd.to_datetime(self.sdet["date_ist"]).min(), pd.to_datetime(self.ledger["obs_date"]).min())
        end = max(pd.to_datetime(self.sdet["date_ist"]).max(), pd.to_datetime(self.ledger["obs_date"]).max())
        self.days = list(pd.date_range(start, end, freq="D").date)
        self.dix = {d: i for i, d in enumerate(self.days)}
        self.sats = sorted(set(self.ledger["satellite"]) | set(self.sdet["satellite"]))
        self.det_owner = pd.Series(self.sdet["object_id"].to_numpy(), index=self.sdet["det_id"].to_numpy())

        # Arrays [satellite, object, day] for the verdict engine (src/eval/exp_a.py)
        self.armP = {**cube(self.ledger, {"ndet": "n_detected", "nnod": "n_no_detection", "nun": "n_unobserved",
                                          "nquiet": "n_nodet_quiet"}, self.sats, self.ids, self.days),
                     "w": np.array([0.3 if s in MODIS else 1.0 for s in self.sats])}
        c = (self.sdet.groupby(["object_id", "satellite", "date_ist"]).size().rename("n").reset_index()
             .rename(columns={"date_ist": "obs_date"}))
        self.armC = cube(c, {"cnt": "n"}, self.sats, self.ids, self.days)
        first = pd.to_datetime(self.sources["first_t"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata").dt.date
        self.first_ix = np.array([self.dix.get(d, 0) for d in first])
        self.ingested = pd.DataFrame(columns=["det_id"])          # ingest session state (in memory)

    def _verify(self) -> dict:
        bad = []
        for rel, info in self.manifest["files"].items():
            p = self.root / rel
            if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != info["sha256"]:
                bad.append(rel)
        return {"checked": True, "files": len(self.manifest["files"]), "mismatched": bad, "ok": not bad}

    def day_index(self, d) -> int:
        d = pd.Timestamp(d).date()
        if d not in self.dix:
            raise KeyError(f"date {d} outside the snapshot ({self.days[0]} .. {self.days[-1]})")
        return self.dix[d]

    def one(self, arm: dict, oid: int) -> dict:
        """Arrays restricted to one object (so single-object verdicts are cheap)."""
        k = self.pos[oid]
        return {key: (v[:, k:k + 1, :] if isinstance(v, np.ndarray) and v.ndim == 3 else v) for key, v in arm.items()}
