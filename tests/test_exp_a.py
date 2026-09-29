import numpy as np

from src.eval.exp_a import (drop_satellite, inject_coverage_loss, inject_real_drop, stratum, verdict,
                            verdict_count, verdict_theta)

DAYS = 150


def _arm(det_rate_base=0.8, det_rate_cur=0.8, n_sat=3, n_obj=4, passes=2):
    ndet = np.zeros((n_sat, n_obj, DAYS)); nnod = np.zeros_like(ndet)
    for t in range(DAYS):
        r = det_rate_cur if t >= DAYS - 30 else det_rate_base
        ndet[:, :, t] = passes * r; nnod[:, :, t] = passes * (1 - r)
    arm = {"ndet": ndet, "nnod": nnod, "nun": np.zeros_like(ndet), "nquiet": np.zeros_like(ndet), "w": np.ones(n_sat)}
    return arm, {"cnt": ndet.copy()}


def test_theta_rule_fires_on_halving_and_not_on_stability():
    e = DAYS - 1
    assert (verdict_theta(_arm(0.8, 0.2)[0], e)["verdict"] == "CHANGED").all()
    assert (verdict_theta(_arm(0.8, 0.8)[0], e)["verdict"] == "STABLE").all()


def test_coverage_loss_moves_counts_but_not_theta():
    arm, cnt = _arm()
    e = DAYS - 1
    p = inject_coverage_loss("P", arm, 0, DAYS - 30, e)
    assert (verdict("P", p, e)["verdict"] == "STABLE").all()          # one of three satellites gone: still decides
    all_gone = arm
    for s in range(3):
        all_gone = inject_coverage_loss("P", all_gone, s, DAYS - 30, e)
    assert (verdict("P", all_gone, e)["verdict"] == "UNCERTAIN").all()
    c = cnt
    for s in range(2):
        c = inject_coverage_loss("C", c, s, DAYS - 30, e)
    assert (verdict_count(c, e)["verdict"] == "CHANGED").all()        # counts read lost coverage as a drop


def test_real_drop_is_detected_by_theta_and_counts():
    arm, cnt = _arm()
    e = DAYS - 1
    assert (verdict("P", inject_real_drop("P", arm, DAYS - 30, e), e)["verdict"] == "CHANGED").all()
    assert (verdict("C", inject_real_drop("C", cnt, DAYS - 30, e), e)["verdict"] == "CHANGED").all()


def test_drop_satellite_and_strata():
    arm, _ = _arm()
    assert drop_satellite("P", arm, 1)["ndet"][1].sum() == 0 and arm["ndet"][1].sum() > 0   # copy, not in place
    assert list(stratum(np.array([0.9, 0.6, 0.4, 0.1]))) == ["A (>=0.70)", "A-B gap (0.50-0.70)", "B (0.30-0.50)", "C (<0.30)"]
