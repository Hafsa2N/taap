import numpy as np
import pandas as pd

from src.objects.associate import ambiguous_flags, associate, d_norm, object_table
from src.objects.lifecycle import as_of, history, resolution_class
from src.objects.regional import regional

T0 = pd.Timestamp("2025-01-01 20:00", tz="UTC")
M_PER_DEG = 111_320.0


def _det(rows):
    """rows: (lat, lon, minutes_after_T0, footprint_km2[, satellite])"""
    df = pd.DataFrame([{"latitude": r[0], "longitude": r[1], "ts_utc": T0 + pd.Timedelta(minutes=r[2]),
                        "footprint_km2": r[3], "satellite": r[4] if len(r) > 4 else "SNPP"} for r in rows])
    df["det_id"] = [f"d{i:05d}" for i in range(len(df))]
    df["date_ist"] = df["ts_utc"].dt.tz_convert("Asia/Kolkata").dt.date
    df["sensor_family"] = np.where(df["satellite"].isin(["TERRA", "AQUA"]), "MODIS", "VIIRS")
    return df


def test_d_norm_scales_with_footprint_and_floors_tiny_ones():
    assert d_norm(375.0, 0.140625) == 1.0
    assert d_norm(1000.0, 0.01) == d_norm(1000.0, 0.05)


def test_near_detections_join_far_ones_split_and_nothing_is_unassigned():
    lat = 20.0
    df = _det([(lat, 85.0, 0, 0.14), (lat + 100 / M_PER_DEG, 85.0, 1, 0.14),   # 100 m apart
               (lat + 5000 / M_PER_DEG, 85.0, 2, 0.14)])                         # 5 km away
    a = associate(df)
    assert a["object_id"].notna().all() and len(a) == len(df)
    assert a["object_id"].iloc[0] == a["object_id"].iloc[1] != a["object_id"].iloc[2]


def test_ambiguous_attachment_keeps_rejected_candidates():
    step = 1500 / M_PER_DEG                      # objects 1.5 km apart (beyond the ~1.1 km nadir radius)
    df = _det([(20.0, 85.0, 0, 0.14), (20.0 + step, 85.0, 1, 0.14), (20.0 + 0.47 * step, 85.0, 2, 0.14)])
    a = associate(df)
    last = a.iloc[2]
    assert last["n_candidates"] == 2 and 0 < last["margin"] < 1
    assert last["object_id"] == a["object_id"].iloc[0]
    chosen, rejected = last["candidates"].split(";")
    assert chosen.startswith(f"{a['object_id'].iloc[0]}:") and rejected.startswith(f"{a['object_id'].iloc[1]}:")


def test_large_modis_footprint_searches_beyond_an_h3_ring():
    # 3 km away: outside any r8 ring-1 disk, but d_norm = 3000 / sqrt(4e6) = 1.5 < 3 for a 4 km2 pixel.
    df = _det([(20.0, 85.0, 0, 0.14), (20.0 + 3000 / M_PER_DEG, 85.0, 5, 4.0, "TERRA")])
    a = associate(df)
    assert a["object_id"].nunique() == 1 and a["d_norm"].iloc[1] < 3


def test_association_is_causal_prefix_run_matches_full_run():
    rng = np.random.default_rng(1)
    rows = [(20 + rng.normal(0, 0.004), 85 + rng.normal(0, 0.004), int(m), 0.14) for m in rng.integers(0, 20000, 300)]
    df = _det(rows)
    full = associate(df)
    cut = T0 + pd.Timedelta(minutes=10000)
    early = df["ts_utc"] <= cut
    prefix = associate(df[early].reset_index(drop=True))
    assert (full[early.to_numpy()]["object_id"].to_numpy() == prefix["object_id"].to_numpy()).all()


def _run(cfg, df, T):
    a = associate(df)
    h = history(df, a, cfg)
    return a, h, as_of(h, pd.Timestamp(T, tz="UTC"), cfg)


def _daily(n_days, lat=20.0, lon=85.0, jitter_m=0.0, seed=0, start_min=0):
    rng = np.random.default_rng(seed)
    return [(lat + rng.normal(0, jitter_m) / M_PER_DEG, lon, start_min + d * 1440, 0.14) for d in range(n_days)]


def test_stable_daily_source_becomes_source_via_event_no_demotion(cfg):
    df = _det(_daily(90, jitter_m=30))
    _, h, o_early = _run(cfg, df, "2025-01-04 23:00")     # 3+ dets within 72 h
    assert o_early["state"].iloc[0] == "EVENT"
    _, _, o = _run(cfg, df, "2025-04-15")
    assert o["state"].iloc[0] == "SOURCE"                 # EVENT -> SOURCE promotion allowed


def test_quiet_objects_are_not_ended_without_coverage(cfg):
    df = _det(_daily(90, jitter_m=30))
    _, _, o = _run(cfg, df, "2026-06-01")                 # >180 days quiet
    assert o["state"].iloc[0] == "SOURCE" and o["quiet_unverified"].iloc[0]
    a = associate(df); h = history(df, a, cfg)
    retired = as_of(h, pd.Timestamp("2026-06-01", tz="UTC"), cfg,
                    coverage_ok=lambda ids, last, t: np.ones(len(ids), bool))
    assert retired["state"].iloc[0] == "RETIRED"


def test_single_day_stray_expires_after_90_days(cfg):
    df = _det([(20.0, 85.0, 0, 0.14)])
    assert _run(cfg, df, "2025-02-01")[2]["state"].iloc[0] == "PROVISIONAL"
    assert _run(cfg, df, "2025-04-15")[2]["state"].iloc[0] == "EXPIRED"


def test_moving_fire_does_not_become_source(cfg):
    # 30 detection days over 90 days, but creeping 60 m/day: same object (small steps), large drift.
    rows = [(20.0 + d * 3 * 60 / M_PER_DEG, 85.0, d * 3 * 1440, 0.14) for d in range(30)]
    _, _, o = _run(cfg, _det(rows), "2025-05-01")
    assert (o["state"] != "SOURCE").all()


def test_lifecycle_as_of_ignores_future_detections(cfg):
    df = _det(_daily(90, jitter_m=30))
    T = pd.Timestamp("2025-02-15", tz="UTC")
    a_full = associate(df); o_full = as_of(history(df, a_full, cfg), T, cfg)
    part = df[df["ts_utc"] <= T].reset_index(drop=True)
    a_part = associate(part); o_part = as_of(history(part, a_part, cfg), T, cfg)
    pd.testing.assert_frame_equal(o_full.reset_index(drop=True), o_part.reset_index(drop=True))


def test_two_sources_under_one_footprint_merge_and_the_merge_is_visible(cfg):
    """Sensor limit: 800 m apart under 750 m pixels cannot be separated. At d_norm < 3 the association
    radius is 3 x 750 m = 2.25 km, so they become ONE object, not two CLUSTERED ones. The merge must
    still be visible: the object's normalised spread is far above a single source's."""
    two = _daily(8) + _daily(8, lat=20.0 + 800 / M_PER_DEG, seed=2, start_min=30)
    one = _daily(16, jitter_m=60, seed=3)
    t2 = object_table(_det([(r[0], r[1], r[2], 0.56) for r in two]), associate(_det([(r[0], r[1], r[2], 0.56) for r in two])))
    t1 = object_table(_det([(r[0], r[1], r[2], 0.56) for r in one]), associate(_det([(r[0], r[1], r[2], 0.56) for r in one])))
    assert len(t2) == 1 and len(t1) == 1
    assert t2["spread_norm"].iloc[0] > 3 * t1["spread_norm"].iloc[0]


def test_ambiguity_is_a_margin_within_twice_positional_noise():
    a = pd.DataFrame({"n_candidates": [0, 1, 2, 2, 3], "margin": [np.nan, np.nan, 0.3, 0.7, 0.1]})
    assert ambiguous_flags(a, 0.25).tolist() == [False, False, True, False, True]
    assert ambiguous_flags(a, None).tolist() == [False, False, True, True, True]   # uncalibrated fallback


def test_resolution_is_uncalibrated_until_measured_then_complex_by_spread(cfg):
    two = _daily(8) + _daily(8, lat=20.0 + 800 / M_PER_DEG, seed=2, start_min=30)
    df = _det([(r[0], r[1], r[2], 0.56) for r in two])
    a, h, o = _run(cfg, df, "2025-01-10")
    tab = object_table(df, a)
    uncal = {**cfg, "resolution": {**cfg["resolution"], "positional_noise_eps": None, "complex_spread_x": None}}
    r = resolution_class(o, tab, uncal)
    assert (r["resolution"] == "UNCALIBRATED").all() and r["attribution_excluded"].all()
    cal = {**cfg, "resolution": {**cfg["resolution"], "positional_noise_eps": 0.25, "complex_spread_x": 0.4}}
    r = resolution_class(o, tab, cal)
    assert r["resolution"].iloc[0] == "COMPLEX" and r["attribution_excluded"].iloc[0]


def test_regional_context_counts_siblings_but_keeps_r8_identity(cfg):
    rows = []
    for k in range(6):                                    # 6 separate sources ~1.5 km apart
        rows += _daily(10, lat=20.0 + k * 1500 / M_PER_DEG, seed=k, start_min=k)
    df = _det(rows)
    a, h, o = _run(cfg, df, "2025-01-12")
    r = regional(h, o, pd.Timestamp("2025-01-12", tz="UTC"), cfg)
    assert len(o) == 6 and r["h3_r8"].nunique() >= 2      # still six objects
    same_r5 = r.groupby("h3_r5").size().max()
    assert r["n_active_siblings_r5"].max() == same_r5 - 1
