import numpy as np
import pandas as pd

from src.observe.ledger import opportunities
from src.observe.passes import build_passes
from src.observe.posterior import posterior
from src.observe.schedule import (CYCLE_S, EPOCH, arm_p_ledger, build_slots, finish_ledger, match_passes,
                                  occurrences, out_of_service, slot_coverage, slot_table)

M = 111_320.0


def _det(rows):
    df = pd.DataFrame([{"latitude": r[0], "longitude": r[1], "ts_utc": pd.Timestamp(r[2], unit="s", tz="UTC"),
                        "satellite": r[3], "footprint_km2": 0.14} for r in rows])
    df["det_id"] = [f"d{i:05d}" for i in range(len(df))]
    df["date_ist"] = df["ts_utc"].dt.tz_convert("Asia/Kolkata").dt.date
    return df


def test_slots_group_same_cycle_phase_and_handle_wraparound():
    t = [EPOCH + 3600, EPOCH + CYCLE_S + 3600 + 60, EPOCH + 2 * CYCLE_S + 3600 - 90,     # one slot
         EPOCH + 7200,                                                                   # another
         EPOCH + CYCLE_S - 30, EPOCH + 2 * CYCLE_S + 40]                                 # straddles the wrap
    passes = pd.DataFrame({"satellite": "NOAA20", "t_mid": t})
    s = build_slots(passes)
    assert s.iloc[0] == s.iloc[1] == s.iloc[2] != s.iloc[3]
    assert s.iloc[4] == s.iloc[5]
    assert slot_table(passes, s)["n_passes"].sort_values().tolist() == [1, 2, 3]


def test_out_of_service_needs_evidence_the_others_were_busy():
    rows = []
    for d, (snpp, others) in enumerate([(0, 80), (0, 3), (5, 80)]):
        t0 = EPOCH + d * 86400 + 20 * 3600
        rows += [(20, 85, t0, "NOAA20")] * others + [(20, 85, t0 + 600, "SNPP")] * snpp
    oos = out_of_service(_det(rows))
    days = sorted({d for _, d in oos})
    assert [s for s, _ in oos] == ["SNPP"] and len(days) == 1        # day 0 only: day 1 is undetermined (quiet)


def _scene():
    """Object at (20, 85). NOAA20 passes daily at 20:00 UTC (a 16-day-periodic schedule). Days 0-31 (dry,
    January): detected. Days 32-39: pass happens, a neighbour 50 km away is detected, object is not.
    Days 40-47: no detections anywhere (the pass leaves no trace). Days 48-55: NOAA20 silent, SNPP busy."""
    base = int(pd.Timestamp("2025-01-01 20:00", tz="UTC").timestamp())
    rows = []
    for d in range(56):
        t = base + d * 86400
        if d < 32:
            rows.append((20.0, 85.0, t, "NOAA20"))
        elif d < 40:
            rows.append((20.0 + 50_000 / M, 85.0, t, "NOAA20"))
        elif d >= 48:
            rows += [(20.0 + 50_000 / M, 85.0, t + 3000, "SNPP")] * 60
    return _det(rows)


def test_arm_p_states_are_orbital_and_qualified():
    det = _scene()
    passes, pid = build_passes(det)
    slot = build_slots(passes)
    slots = slot_table(passes, slot)
    obj = pd.DataFrame({"lat": [20.0], "lon": [85.0]}, index=pd.Index([7], name="object_id"))
    src = obj.assign(first_date=[det["date_ist"].min()])
    assign = pd.DataFrame({"object_id": np.where(det["latitude"] == 20.0, 7, 99)})
    cover = slot_coverage(obj, det, pid, slot, ["01", "02"], 150)
    t0, t1 = int(det["ts_utc"].min().timestamp()), int(det["ts_utc"].max().timestamp())
    occ = occurrences(slots[slots["satellite"] == "NOAA20"], t0, t1)
    matched = match_passes(occ, passes)
    med = opportunities(obj, det, pid, 150)
    led = arm_p_ledger(src, det, assign, passes, pid, med, cover, occ, matched, out_of_service(det))
    n20 = led[led["satellite"] == "NOAA20"].set_index("obs_date").sort_index()
    day = lambda k: (pd.Timestamp("2025-01-02") + pd.Timedelta(days=k)).date()   # 20:00 UTC -> next IST date
    assert n20.loc[day(5), "n_detected"] == 1
    assert n20.loc[day(35), "n_nodet_active"] == 1                   # pass happened; region active; object quiet
    assert n20.loc[day(44), "n_nodet_quiet"] == 1                    # no trace anywhere: cloud OR stand-down
    assert n20.loc[day(50), "n_no_pass"] == 1                        # NOAA20 out of service while SNPP busy


def test_arm_p_theta_counts_quiet_passes_but_ignores_no_pass():
    v = pd.DataFrame({"object_id": 1, "obs_date": range(4), "satellite": "NOAA20",
                      "n_detected": [1, 0, 0, 0], "n_nodet_active": [0, 1, 0, 0],
                      "n_nodet_quiet": [0, 0, 1, 0], "n_no_pass": [0, 0, 0, 1]})
    empty = pd.DataFrame(columns=["object_id", "obs_date", "satellite", "n_detected", "n_no_detection", "n_unobserved"])
    led = finish_ledger(v, empty, 0.3)
    p = posterior(led).iloc[0]
    assert (p["alpha"], p["beta"]) == (2, 3)                          # 1 detection; 2 no-detections (active + quiet)
    more = led.assign(n_unobserved=led["n_unobserved"] + 5)
    assert posterior(more).iloc[0]["theta_mean"] == p["theta_mean"]  # NO_PASS never moves theta


def test_causal_phase_follows_drift_that_breaks_a_fixed_schedule():
    """A pass drifting +1 min per 16-day cycle: after ~12 cycles a fixed-phase slot misses (+/-10 min);
    the causal trailing-90-day phase keeps matching, using only past passes."""
    from src.observe.schedule import occurrences_causal
    t = [EPOCH + 3600 + k * CYCLE_S + 60 * k for k in range(30)]
    passes = pd.DataFrame({"satellite": "SNPP", "t_mid": t})
    slot = build_slots(passes)
    assert slot.nunique() == 1
    fixed = occurrences(slot_table(passes, slot).assign(phase=int(phase([t[0]])[0])), t[0] - 60, t[-1] + 60)
    causal = occurrences_causal(passes, slot, t[0] - 60, t[-1] + 60)
    frac = lambda occ: match_passes(occ, passes).notna().mean()
    assert frac(fixed) < 0.5 and frac(causal) == 1.0


from src.observe.schedule import phase  # noqa: E402
