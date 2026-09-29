"""End-to-end tests of the TAAP service against the committed demo snapshot (real data)."""
from pathlib import Path

import pytest

SNAP = Path(__file__).resolve().parents[1] / "demo_snapshot"
pytestmark = pytest.mark.skipif(not (SNAP / "manifest.json").exists(), reason="demo_snapshot not built")


@pytest.fixture(scope="module")
def client():
    from fastapi.testclient import TestClient
    from src.api.app import app
    return TestClient(app)


def test_snapshot_integrity(client):
    h = client.get("/api/health").json()
    assert h["integrity"]["ok"] and h["integrity"]["mismatched"] == []


def test_sources_have_live_verdicts(client):
    r = client.get("/api/sources", params={"as_of": "2026-05-31"}).json()
    assert r["n"] == 303
    lead = next(s for s in r["sources"] if s["id"] == 71)
    assert (lead["P"], lead["C"]) == ("STABLE", "CHANGED")          # the SNPP-outage illustration
    assert 0.7 < lead["coverage"] < 0.72


def test_profile_recomputes_lifecycle_and_matches_frozen(client):
    s = client.get("/api/sources/71").json()
    assert s["lifecycle"]["state"] == "SOURCE" and s["lifecycle"]["resolution"] == "DISCRETE"
    assert s["recomputed"]["matches_frozen_snapshot"]
    assert s["context"]["cause_category"] is None                  # no classifier: never a cause category


def test_ledger_shows_snpp_outage_as_no_pass_and_excludes_it(client):
    L = client.get("/api/sources/71/ledger", params={"start": "2026-05-01", "end": "2026-05-31"}).json()
    assert set(L["bands"]["SNPP"]) <= {"NO_PASS", "NONE"} and "NO_PASS" in L["bands"]["SNPP"]
    assert L["bands"]["NOAA20"].count("PASS_DETECTED") > 0
    assert 0 < L["posterior"]["coverage"] < 1


def test_ingest_is_idempotent_and_quarantines(client):
    client.post("/api/ingest/reset")
    f = "VIIRS_NOAA20_SP_20260424_5d.csv"
    first = client.post("/api/ingest", params={"file": f}).json()
    again = client.post("/api/ingest", params={"file": f}).json()
    assert first["new_rows"] > 0 and again["new_rows"] == 0
    bad = client.post("/api/ingest", params={"file": "SYNTHETIC_corrupted_" + f}).json()
    assert bad["synthetic"] and bad["quarantined"] > 0 and "bt_mir_range" in bad["fields_nulled_row_kept"]
    assert bad["new_rows"] == 0                                    # corrupted re-delivery of real pixels: duplicates


def test_replay_reproduces_the_lead_source(client):
    r = client.post("/api/pipeline/replay", params={"radius_km": 25}).json()
    lead = [x for x in r["sources"] if x["frozen_source"] == 71]
    assert lead and lead[0]["jaccard_vs_frozen"] > 0.95
