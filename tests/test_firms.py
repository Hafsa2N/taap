from datetime import date

import pytest

from src.ingest import firms


def test_chunks_respect_api_cap_and_cover_range_exactly():
    ch = firms.chunk_dates(date(2025, 1, 1), date(2025, 1, 12), 5)
    assert ch == [(date(2025, 1, 1), 5), (date(2025, 1, 6), 5), (date(2025, 1, 11), 2)]
    assert all(d <= 5 for _, d in ch)


def test_plan_prefers_sp_fills_tail_with_nrt_and_reports_holes():
    fams = {"VIIRS_SNPP": {"sp": "VIIRS_SNPP_SP", "nrt": "VIIRS_SNPP_NRT"},
            "VIIRS_NOAA21": {"sp": None, "nrt": "VIIRS_NOAA21_NRT"}}
    avail = {"VIIRS_SNPP_SP": (date(2012, 1, 20), date(2026, 5, 31)),
             "VIIRS_SNPP_NRT": (date(2026, 5, 1), date(2026, 9, 27)),
             "VIIRS_NOAA21_NRT": (date(2025, 3, 1), date(2026, 9, 27))}
    segs, warns = firms.plan_segments(fams, avail, date(2024, 9, 1), date(2026, 8, 31))
    snpp = [s for s in segs if s.family == "VIIRS_SNPP"]
    assert [(s.version_class, s.start, s.end) for s in snpp] == [
        ("SP", date(2024, 9, 1), date(2026, 5, 31)),
        ("NRT", date(2026, 6, 1), date(2026, 8, 31)),       # no overlap with SP
    ]
    assert any("VIIRS_NOAA21" in w and "2024-09-01" in w for w in warns)   # hole before N21 NRT


def test_header_only_is_empty_not_failure_and_error_text_is_invalid():
    assert firms.classify_response("latitude,longitude,acq_date\n") == ("EMPTY", 0)
    assert firms.classify_response("latitude,longitude\n1,2\n3,4\n") == ("OK", 2)
    with pytest.raises(firms.InvalidResponse):
        firms.classify_response("Invalid MAP_KEY.")


class FakeSession:
    def __init__(self, responses):
        self.responses, self.calls = list(responses), 0

    def get(self, url, timeout):
        self.calls += 1
        status, text = self.responses.pop(0)
        return type("R", (), {"status_code": status, "text": text})()


def test_fetch_is_atomic_and_resumable(tmp_path):
    out = tmp_path / "VIIRS_SNPP_SP_20250101_5d.csv"
    s = FakeSession([(200, "latitude,longitude\n20,85\n")])
    assert firms.fetch_chunk(s, "u", out, key="K", retries=3, timeout_s=1, sleep=lambda _: None) == ("OK", 1)
    assert out.exists() and not out.with_suffix(".tmp").exists()
    assert firms.fetch_chunk(s, "u", out, key="K", retries=3, timeout_s=1)[0] == "SKIPPED"
    assert s.calls == 1


def test_invalid_key_fails_fast_writes_nothing_and_redacts_key(tmp_path):
    out = tmp_path / "x_20250101_5d.csv"
    s = FakeSession([(200, "Invalid MAP_KEY SECRET123")] * 3)
    with pytest.raises(firms.InvalidResponse) as e:
        firms.fetch_chunk(s, "u", out, key="SECRET123", retries=3, timeout_s=1, sleep=lambda _: None)
    assert s.calls == 1 and not out.exists()
    assert "SECRET123" not in str(e.value)


def test_transient_error_is_retried(tmp_path):
    out = tmp_path / "x_20250101_5d.csv"
    s = FakeSession([(503, "busy"), (200, "latitude,longitude\n")])
    assert firms.fetch_chunk(s, "u", out, key="K", retries=3, timeout_s=1, sleep=lambda _: None)[0] == "EMPTY"


def test_parse_availability():
    txt = "data_id,min_date,max_date\nMODIS_SP,2000-11-01,2026-06-30\nVIIRS_NOAA21_NRT,2024-01-17,2026-09-27\n"
    a = firms.parse_availability(txt)
    assert a["MODIS_SP"] == (date(2000, 11, 1), date(2026, 6, 30))
