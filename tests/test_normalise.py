import pandas as pd

from src.ingest.normalise import new_rows, normalise, read_raw

BBOX = [81.3, 17.8, 87.5, 22.6]


def _norm(cfg, paths):
    return normalise(read_raw(paths), cfg["normalise"], bbox=BBOX)


def test_utc_2200_is_ist_night_next_day(cfg, write_raw):
    p = write_raw("VIIRS_SNPP_SP", ["20.1,85.1,330,0.4,0.4,2025-01-01,2200,N,VIIRS,n,2,290,5,N,0"])
    d, _ = _norm(cfg, [p])
    ts = d.loc[0, "ts_ist"]
    assert str(ts.tz) == "Asia/Kolkata"
    assert (ts.hour, ts.minute, str(d.loc[0, "date_ist"])) == (3, 30, "2025-01-02")
    assert d.loc[0, "ts_utc"] == pd.Timestamp("2025-01-01 22:00", tz="UTC")


def test_short_acq_time_and_viirs_vs_modis_harmonisation(cfg, write_raw):
    v = write_raw("VIIRS_NOAA20_NRT", ["20.1,85.1,367,0.4,0.4,2025-01-01,752,N20,VIIRS,high,2.0NRT,300,9,D,"])
    m = write_raw("MODIS_SP", ["20.2,85.2,380,1.2,1.1,2025-01-01,510,Terra,MODIS,85,6.03,300,40,D,0",
                               "20.3,85.3,310,1.0,1.0,2025-01-01,820,A,MODIS,25,6.03,295,4,D,2"])
    d, q = _norm(cfg, [v, m])
    assert q.empty
    d = d.set_index("satellite")
    assert d.loc["NOAA20", "ts_utc"] == pd.Timestamp("2025-01-01 07:52", tz="UTC")
    assert d.loc["NOAA20", "version_class"] == "NRT" and d.loc["TERRA", "version_class"] == "SP"
    assert d.loc["NOAA20", "confidence_class"] == "h"
    assert d.loc["TERRA", "confidence_class"] == "h" and d.loc["AQUA", "confidence_class"] == "l"
    assert d.loc["NOAA20", "saturation_state"] == "SATURATED"
    # VIIRS thresholds must never be applied to MODIS, even at 380 K.
    assert (d.loc[["TERRA", "AQUA"], "saturation_state"] == "NOT_APPLICABLE").all()
    assert d.loc["TERRA", "bt_mir"] == 380 and pd.isna(d.loc["NOAA20", "fire_type"])


def test_bad_field_nulled_row_kept_bad_location_quarantined(cfg, write_raw):
    p = write_raw("VIIRS_SNPP_SP", [
        "20.1,85.1,999,0.4,0.4,2025-01-01,0800,N,VIIRS,n,2,290,-5,D,0",   # bad BT + FRP
        "95.0,85.1,330,0.4,0.4,2025-01-01,0800,N,VIIRS,n,2,290,5,D,0",    # impossible latitude
        "20.1,85.1,330,0.4,0.4,2025-13-01,0800,N,VIIRS,n,2,290,5,D,0",    # impossible date
        "10.0,85.1,330,0.4,0.4,2025-01-01,0800,N,VIIRS,n,2,290,5,D,0",    # outside bbox
    ])
    d, q = _norm(cfg, [p])
    assert len(d) == 1 and pd.isna(d.loc[0, "bt_mir"]) and pd.isna(d.loc[0, "frp"])
    assert d.loc[0, "latitude"] == 20.1 and "bt_mir_range" in d.loc[0, "qc_flags"]
    assert sorted(q["reason"]) == ["bad_latlon;", "bad_timestamp;", "outside_bbox;"]


def test_reingesting_same_file_adds_zero_rows(cfg, write_raw):
    p = write_raw("VIIRS_SNPP_SP", ["20.1,85.1,330,0.4,0.4,2025-01-01,0800,N,VIIRS,n,2,290,5,D,0",
                                    "20.2,85.2,331,0.4,0.4,2025-01-01,0800,N,VIIRS,n,2,290,6,D,0"])
    first, _ = _norm(cfg, [p])
    again, _ = _norm(cfg, [p])
    assert len(first) == 2 and len(new_rows(first, again)) == 0


def test_corrupted_redelivery_of_same_pixel_is_a_duplicate_not_new(cfg, write_raw):
    good = write_raw("VIIRS_SNPP_SP", ["20.1,85.1,330,0.4,0.4,2025-01-01,0800,N,VIIRS,n,2,290,5,D,0"])
    first, _ = _norm(cfg, [good])
    bad = write_raw("VIIRS_SNPP_SP", ["20.1,85.1,9999,0.4,0.4,2025-01-01,0800,N,VIIRS,n,2,290,-3,D,0"], start="20250102")
    again, _ = _norm(cfg, [bad])
    assert len(new_rows(first, again)) == 0
