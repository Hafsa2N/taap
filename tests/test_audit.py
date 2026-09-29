"""End-to-end audit on SYNTHETIC detections. These numbers mean nothing about Odisha;
the tests only check that the gate and the five decisions are produced correctly."""
import numpy as np
import pandas as pd

from src.audit.report import run_audit
from src.ingest.normalise import normalise


def _synthetic(n_days: int, per_day: int, seed=0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    days = pd.date_range("2025-01-01", periods=n_days, freq="D")
    rows = []
    for d in days:
        for _ in range(per_day):
            src = rng.choice(["VIIRS_SNPP_SP", "VIIRS_NOAA20_SP", "MODIS_SP"])
            viirs = src.startswith("VIIRS")
            mir = rng.uniform(300, 370) if viirs else rng.uniform(300, 420)
            rows.append({
                "latitude": str(rng.uniform(18, 22)), "longitude": str(rng.uniform(82, 87)),
                "bright_ti4" if viirs else "brightness": str(mir),
                "bright_ti5" if viirs else "bright_t31": str(rng.uniform(280, 310)),
                "scan": "0.4", "track": "0.4", "acq_date": d.strftime("%Y-%m-%d"),
                "acq_time": str(rng.choice([745, 2010])), "satellite": "N" if viirs else "Terra",
                "confidence": rng.choice(["l", "n", "h"]) if viirs else str(rng.integers(0, 100)),
                "version": "2", "frp": "5", "daynight": "D", "type": "0",
                "source": src, "file": f"{src}_x.csv"})
    return pd.DataFrame(rows)


def test_full_year_passes_gate_and_writes_five_decisions(cfg):
    det, q = normalise(_synthetic(360, 16), cfg["normalise"], bbox=cfg["aoi"]["bbox"])
    note, res, out = run_audit(det, q, cfg)
    assert res["gate"]["pass"], res["gate"]
    assert note.count("**DECISION:**") == 5
    assert "GATE: PASS" in note
    assert "n_confirming_sensors" in out


def test_short_or_small_pull_is_no_go(cfg):
    det, q = normalise(_synthetic(40, 5), cfg["normalise"], bbox=cfg["aoi"]["bbox"])
    _, res, _ = run_audit(det, q, cfg)
    assert not res["gate"]["pass"]
    assert any("valid detections" in r for r in res["gate"]["reasons"])
    assert any("days of coverage" in r for r in res["gate"]["reasons"])


def _did_frame(counts):
    """counts: {(satellite, path, month): n}"""
    rows = []
    for (sat, vclass, month), n in counts.items():
        for k in range(n):
            rows.append({"satellite": sat, "version_class": vclass,
                         "ts_utc": pd.Timestamp(month + "-10", tz="UTC") + pd.Timedelta(minutes=k),
                         "frp": 5.0, "confidence_class": "n", "bt_mir": 330.0, "daynight": "D",
                         "footprint_km2": 0.2})
    return pd.DataFrame(rows)


def _scenario(n21_placebo_later, snpp_main_later):
    return _did_frame({
        # placebo: Sep 2024 vs Sep 2025, nobody changes path
        ("SNPP", "SP", "2024-09"): 400, ("SNPP", "SP", "2025-09"): 400,
        ("NOAA21", "NRT", "2024-09"): 400, ("NOAA21", "NRT", "2025-09"): n21_placebo_later,
        # main: Jul 2025 (SP) vs Jul 2026 (NRT); control halves year on year
        ("SNPP", "SP", "2025-07"): 400, ("SNPP", "NRT", "2026-07"): snpp_main_later,
        ("NOAA21", "NRT", "2025-07"): 400, ("NOAA21", "NRT", "2026-07"): 200,
    })


def test_did_estimator_recovers_planted_effect_when_placebo_holds(cfg):
    """Estimator correctness: SNPP drops 4x while control halves -> path ratio 0.5."""
    from src.audit.checks import same_month_did
    res = same_month_did(_scenario(400, 100), cfg["audit"])
    assert abs(res["placebo_pool"].at["SNPP", "path_ratio"] - 1) < 1e-9
    assert abs(res["main_pool"].at["SNPP", "path_ratio"] - 0.5) < 1e-9
    assert res["credible"] and "PASS, every" in res["verdict"] and "OUTSIDE" in res["verdict"]


def test_drifting_control_fails_placebo_and_voids_main_estimate(cfg):
    """Identifying assumption: NOAA-21 doubles with no path change anywhere.
    The main estimate is still computed, but must be flagged untrustworthy."""
    from src.audit.checks import same_month_did
    res = same_month_did(_scenario(800, 100), cfg["audit"])
    assert abs(res["placebo_pool"].at["SNPP", "path_ratio"] - 0.5) < 1e-9
    assert not res["credible"] and "SNPP" not in res["identified"]
    assert "FAIL for SNPP" in res["verdict"] and "SNPP x0.50 [NOT identified" in res["verdict"]
