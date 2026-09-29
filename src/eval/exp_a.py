"""Experiment A engine. Protocol: docs/protocol_exp_a.md (locked) + Addendum 1.

Each arm is a dict of arrays shaped [satellite, object, day]:
    P, M:  ndet, nnod, nun (+ nquiet for P), and a per-satellite weight w (MODIS 0.3 in P)
    C:     cnt (detections)
Manipulations (SNPP removal, injections) are array edits; a verdict is a pure function of arrays,
so every counterfactual is "the same function on edited arrays".
"""
from __future__ import annotations

import numpy as np
import pandas as pd

CUR, BASE = 30, 90
EFFECT, PROB, MIN_COV, MIN_BASE = 0.5, 0.95, 0.5, 5
N_MC = 4000
SEASON = {12: "dry", 1: "dry", 2: "dry", 3: "dry", 4: "dry", 5: "transition", 10: "transition", 11: "transition",
          6: "monsoon", 7: "monsoon", 8: "monsoon", 9: "monsoon"}


def cube(df: pd.DataFrame, cols, sats, objs, days) -> dict:
    si = {s: i for i, s in enumerate(sats)}
    oi = {o: i for i, o in enumerate(objs)}
    di = {d: i for i, d in enumerate(days)}
    d = df[df["satellite"].isin(si) & df["object_id"].isin(oi) & df["obs_date"].isin(di)]
    s_ix = d["satellite"].map(si).to_numpy()
    o_ix = d["object_id"].map(oi).to_numpy()
    t_ix = d["obs_date"].map(di).to_numpy()
    out = {}
    for c, src in cols.items():
        a = np.zeros((len(sats), len(objs), len(days)), dtype=np.float64)
        np.add.at(a, (s_ix, o_ix, t_ix), d[src].to_numpy(dtype=float))
        out[c] = a
    return out


def _win(a, lo, hi):
    return a[:, :, lo:hi + 1].sum(axis=2)          # -> [sat, obj]


def verdict_theta(arm: dict, e: int, rng_seed: int = 0) -> pd.DataFrame:
    """Arms P and M. e = index of the current window's last day."""
    w = arm["w"][:, None]
    c0, c1, b0, b1 = e - CUR + 1, e, e - CUR - BASE + 1, e - CUR
    A_c = 1 + (w * _win(arm["ndet"], c0, c1)).sum(0); B_c = 1 + (w * _win(arm["nnod"], c0, c1)).sum(0)
    A_b = 1 + (w * _win(arm["ndet"], b0, b1)).sum(0); B_b = 1 + (w * _win(arm["nnod"], b0, b1)).sum(0)
    obs = (_win(arm["ndet"], c0, c1) + _win(arm["nnod"], c0, c1)).sum(0)
    un = _win(arm["nun"], c0, c1).sum(0)
    cov = np.divide(obs, obs + un, out=np.zeros_like(obs), where=(obs + un) > 0)
    rng = np.random.default_rng(rng_seed)
    tc = rng.beta(A_c, B_c, size=(N_MC, len(A_c)))
    tb = rng.beta(A_b, B_b, size=(N_MC, len(A_b)))
    p = (tc < EFFECT * tb).mean(0)
    v = np.where(cov < MIN_COV, "UNCERTAIN", np.where(p >= PROB, "CHANGED", "STABLE"))
    out = pd.DataFrame({"verdict": v, "p_drop": p, "coverage": cov})
    if "nquiet" in arm:
        nq = _win(arm["nquiet"], c0, c1).sum(0)
        nn = _win(arm["nnod"], c0, c1).sum(0)
        out["quiet_share"] = np.divide(nq, nn, out=np.full_like(nq, np.nan), where=nn > 0)
    return out


def verdict_count(arm: dict, e: int) -> pd.DataFrame:
    c0, c1, b0, b1 = e - CUR + 1, e, e - CUR - BASE + 1, e - CUR
    cur = _win(arm["cnt"], c0, c1).sum(0)
    base = _win(arm["cnt"], b0, b1).sum(0)
    changed = (base >= MIN_BASE) & (cur / CUR < EFFECT * base / BASE)
    return pd.DataFrame({"verdict": np.where(changed, "CHANGED", "STABLE"), "base_count": base, "cur_count": cur})


def verdict(name: str, arm: dict, e: int) -> pd.DataFrame:
    return verdict_count(arm, e) if name == "C" else verdict_theta(arm, e)


# ------------------------------------------------------------------ manipulations (return edited copies)

def _copy(arm):
    return {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in arm.items()}


def drop_satellite(name, arm, s_idx):
    a = _copy(arm)
    for k in ("ndet", "nnod", "nun", "nquiet", "cnt"):
        if k in a:
            a[k][s_idx] = 0
    return a


def inject_coverage_loss(name, arm, s_idx, lo, hi):
    """I1: satellite s loses all passes on days lo..hi."""
    a = _copy(arm)
    if name == "C":
        a["cnt"][s_idx, :, lo:hi + 1] = 0
    else:
        a["nun"][s_idx, :, lo:hi + 1] += a["ndet"][s_idx, :, lo:hi + 1] + a["nnod"][s_idx, :, lo:hi + 1]
        for k in ("ndet", "nnod", "nquiet"):
            if k in a:
                a[k][s_idx, :, lo:hi + 1] = 0
    return a


def inject_real_drop(name, arm, lo, hi):
    """I2: the objects' OWN detections vanish on days lo..hi; passes and regional activity untouched."""
    a = _copy(arm)
    if name == "C":
        a["cnt"][:, :, lo:hi + 1] = 0
    else:
        a["nnod"][:, :, lo:hi + 1] += a["ndet"][:, :, lo:hi + 1]
        a["ndet"][:, :, lo:hi + 1] = 0
    return a


def boot_rate(x: np.ndarray, reps: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    x = np.asarray(x, dtype=float)
    if len(x) == 0:
        return np.nan, np.nan, np.nan
    rng = np.random.default_rng(seed)
    b = rng.choice(x, size=(reps, len(x)), replace=True).mean(1)
    return float(x.mean()), float(np.quantile(b, .025)), float(np.quantile(b, .975))


def stratum(cov: np.ndarray) -> np.ndarray:
    return np.select([cov >= 0.7, cov >= 0.5, cov >= 0.3], ["A (>=0.70)", "A-B gap (0.50-0.70)", "B (0.30-0.50)"],
                     "C (<0.30)")
