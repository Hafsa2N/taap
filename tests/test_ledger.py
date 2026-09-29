import numpy as np
import pandas as pd

from src.objects.associate import associate
from src.objects.lifecycle import as_of, history
from src.observe.ledger import build_ledger, opportunities
from src.observe.passes import build_passes
from src.observe.posterior import posterior

M = 111_320.0
EXP = {"NOAA20": 2, "SNPP": 2}


def _det(rows):
    """rows: (lat, lon, ts string, satellite)"""
    df = pd.DataFrame([{"latitude": r[0], "longitude": r[1], "ts_utc": pd.Timestamp(r[2], tz="UTC"),
                        "satellite": r[3], "footprint_km2": 0.14} for r in rows])
    df["det_id"] = [f"d{i:05d}" for i in range(len(df))]
    df["date_ist"] = df["ts_utc"].dt.tz_convert("Asia/Kolkata").dt.date
    df["sensor_family"] = "VIIRS"
    return df


def _scene(days=90, snpp_out=()):
    """A stable source at (20, 85), a busy neighbour 50 km away, a one-off fire 100 km away.
    Each day, NOAA20 and SNPP each pass once (night, ~20:00 UTC) and see both persistent sites."""
    rows = []
    for d in range(days):
        day = pd.Timestamp("2025-01-01") + pd.Timedelta(days=d)
        for sat, minute in (("NOAA20", 0), ("SNPP", 50)):
            if sat == "SNPP" and d in snpp_out:
                continue
            t = (day + pd.Timedelta(hours=20, minutes=minute)).strftime("%Y-%m-%d %H:%M")
            if d % 3 != 2:                                  # source detected 2 of every 3 days
                rows.append((20.0, 85.0, t, sat))
            rows.append((20.0 + 50_000 / M, 85.0, t, sat))  # neighbour: proves the pass happened
    rows.append((20.0 - 100_000 / M, 85.0, "2025-02-01 08:00", "NOAA20"))   # one-off fire
    return _det(rows)


def _ledger(cfg, df, snpp_out=()):
    a = associate(df)
    h = history(df, a, cfg)
    T = df["ts_utc"].max()
    o = as_of(h, T, cfg)
    passes, pid = build_passes(df)
    src = o[o["state"] == "SOURCE"].copy()
    src["first_date"] = pd.to_datetime(src["first_t"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata").dt.date
    opp = opportunities(o, df, pid, radius_km=150)
    led = build_ledger(src, passes, opp, a, pid, EXP, T.tz_convert("Asia/Kolkata").date())
    return a, o, led


def test_passes_split_by_satellite_and_gap():
    df = _det([(20, 85, "2025-01-01 20:00", "SNPP"), (20.1, 85, "2025-01-01 20:01", "SNPP"),
               (20, 85, "2025-01-01 20:02", "NOAA20"), (20, 85, "2025-01-01 22:00", "SNPP")])
    passes, pid = build_passes(df)
    assert len(passes) == 3 and pid.iloc[0] == pid.iloc[1] != pid.iloc[3]


def test_source_only(cfg):
    """EVENT and PROVISIONAL objects must have zero ledger rows."""
    a, o, led = _ledger(cfg, _scene())
    non_source = set(o.index[o["state"] != "SOURCE"])
    assert len(non_source) >= 1 and len(led) > 0
    assert not set(led["object_id"]) & non_source


def test_not_observed_excluded(cfg):
    """Adding NOT_OBSERVED slots must not change the posterior at all."""
    _, _, led = _ledger(cfg, _scene())
    more = led.copy()
    more["n_unobserved"] = more["n_unobserved"] + 7
    p1, p2 = posterior(led), posterior(more)
    for c in ("alpha", "beta", "theta_mean", "theta_lo", "theta_hi"):
        pd.testing.assert_series_equal(p1[c], p2[c])
    assert (p2["coverage"] < p1["coverage"]).all()          # coverage, not theta, carries it


def test_outage_is_not_observed_not_no_detection(cfg):
    out = set(range(40, 55))
    _, o, led = _ledger(cfg, _scene(snpp_out=out), snpp_out=out)
    snpp = led[led["satellite"] == "SNPP"].set_index("obs_date")
    day = (pd.Timestamp("2025-01-01") + pd.Timedelta(days=45)).date()
    r = snpp.loc[day]
    r = r.iloc[0] if isinstance(r, pd.DataFrame) else r
    assert r["n_detected"] == 0 and r["n_no_detection"] == 0 and r["n_unobserved"] == 2
    n20 = led[(led["satellite"] == "NOAA20")].set_index("obs_date").loc[day]
    n20 = n20.iloc[0] if isinstance(n20, pd.DataFrame) else n20
    assert n20["n_detected"] + n20["n_no_detection"] == 1   # partial loss, not blackout


def test_theta_reflects_detection_rate_given_opportunity(cfg):
    _, _, led = _ledger(cfg, _scene())
    p = posterior(led).iloc[0]
    assert abs(p["theta_mean"] - 2 / 3) < 0.05


def test_ledger_backfills_from_first_seen(cfg):
    _, o, led = _ledger(cfg, _scene())
    oid = led["object_id"].iloc[0]
    first = pd.to_datetime(o.at[oid, "first_t"], unit="s", utc=True).tz_convert("Asia/Kolkata").date()
    assert led[led["object_id"] == oid]["obs_date"].min() == first
