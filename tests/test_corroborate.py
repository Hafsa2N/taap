import numpy as np
import pandas as pd

from src.ingest.corroborate import candidate_pairs, corroborate, haversine_m


def _df(lat, lon, ts, sat):
    return pd.DataFrame({"latitude": lat, "longitude": lon, "ts_utc": ts, "satellite": sat})


def test_pair_straddling_time_bucket_edge_is_linked():
    base = pd.Timestamp("2025-01-01 00:14:59", tz="UTC")
    out = corroborate(_df([20.0, 20.001], [85.0, 85.0], [base, base + pd.Timedelta(seconds=2)],
                          ["NOAA20", "NOAA21"]))
    assert list(out["n_confirming_sensors"]) == [2, 2]


def test_non_nanosecond_timestamps_still_filter_by_time():
    """Regression: int64 of a datetime64[us] column is microseconds, not ns.

    With the naive `astype('int64') // 10**9` both rows land in one bucket and a
    2-hour gap gets linked. This must stay unlinked whatever the column unit is.
    """
    ts = pd.Series(pd.to_datetime(["2025-01-01 08:00", "2025-01-01 10:00"], utc=True)).astype(
        "datetime64[us, UTC]")
    for unit_ts in (ts, ts.astype("datetime64[s, UTC]"), ts.astype("datetime64[ns, UTC]")):
        out = corroborate(_df([20.0, 20.0], [85.0, 85.0], unit_ts, ["SNPP", "NOAA20"]))
        assert list(out["n_confirming_sensors"]) == [1, 1], unit_ts.dtype


def test_same_satellite_not_linked_and_three_way_is_one_group():
    t = pd.Timestamp("2025-01-01 08:00", tz="UTC")
    ts = [t, t + pd.Timedelta(minutes=5), t + pd.Timedelta(minutes=10), t]
    out = corroborate(_df([20.0, 20.001, 20.002, 20.0005], [85.0] * 4, ts,
                          ["SNPP", "NOAA20", "NOAA21", "SNPP"]))
    assert len(out) == 4                                          # nothing deleted
    assert out["corroboration_group_id"].nunique() == 1
    assert (out["n_confirming_sensors"] == 3).all()


def test_grid_search_matches_brute_force():
    rng = np.random.default_rng(0)
    n = 400
    lat = 21 + rng.uniform(0, 0.03, n)
    lon = 85 + rng.uniform(0, 0.03, n)
    ts = pd.Timestamp("2025-01-01", tz="UTC") + pd.to_timedelta(rng.integers(0, 7200, n), unit="s")
    sat = rng.choice(["SNPP", "NOAA20", "NOAA21", "AQUA"], n)
    df = _df(lat, lon, ts, sat)
    got = set(map(tuple, candidate_pairs(df, 500, 900)[["i", "j"]].to_numpy()))
    I, J = np.triu_indices(n, 1)
    t = (ts - pd.Timestamp("1970-01-01", tz="UTC")).total_seconds().to_numpy()   # unit-safe
    ok = ((haversine_m(lat[I], lon[I], lat[J], lon[J]) <= 500) & (np.abs(t[I] - t[J]) <= 900)
          & (sat[I] != sat[J]))
    assert got == set(zip(I[ok], J[ok])) and len(got) > 0
