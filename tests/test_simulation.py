"""ANDES simulation tests with hand-calculated expectations (about 1-2 min)."""

import numpy as np
import pytest

from freqresponse_screen import sfr
from freqresponse_screen.metrics import evaluate
from freqresponse_screen.scenario import Event, Scenario, ibr_units_for_step
from freqresponse_screen.screen import run_record
from freqresponse_screen.settings import Settings
from freqresponse_screen.simulate import run

T_EV = 1.0


@pytest.fixture(scope="module")
def trip38():
    s = Settings()
    sc = Scenario(Event("gen_trip", 38))
    return sc, s, run(sc, s)


def test_unit_trip_completes(trip38):
    _, _, r = trip38
    assert r.status == "completed"
    assert 38 not in r.machines_online and len(r.machines_online) == 9


def test_inertia_online_by_hand(trip38):
    """Ek = sum of H*S over the 9 machines left, with generator 39 at the fleet average."""
    from freqresponse_screen.case import fleet_average_h, read_case
    sheets = read_case()
    g = sheets["GENROU"]
    others = g[(g["bus"] != 39) & (g["bus"] != 38)]
    hand = float((others["M"] / 2 * others["Sn"]).sum()) + fleet_average_h(sheets) * 1199.0
    assert trip38[2].ek_mws == pytest.approx(hand, rel=1e-6)


def test_initial_rocof_matches_swing_equation(trip38):
    _, s, r = trip38
    m = evaluate(r, s.criteria, T_EV)
    assert m.rocof_initial_hz_s < 0
    assert m.rocof_initial_hz_s == pytest.approx(m.rocof_hand_hz_s, rel=0.12)


def test_low_order_model_agrees(trip38):
    sc, s, r = trip38
    m = evaluate(r, s.criteria, T_EV)
    t, f = sfr.simulate(sfr.build(sc, s), r.dp_step_mw, 19.0)
    assert f[-1] == pytest.approx(m.settle_hz, abs=0.03)
    dev_a, dev_s = 60 - m.extreme_hz, 60 - f.min()
    assert 0.6 * dev_s < dev_a <= 1.05 * dev_s       # ANDES nadir within the check, not deeper
    assert abs(t[np.argmin(f)] - m.t_extreme_s) < 0.4


def test_as_published_inertia_is_much_larger():
    s = Settings()
    s.model.h39_mode = "as_published"
    r = run(Scenario(Event("gen_trip", 38)), s)
    assert r.ek_mws > 80000       # generator 39 alone holds 59,950 MW*s
    m = evaluate(r, s.criteria, T_EV)
    assert abs(m.rocof_hand_hz_s) < 0.3


def test_load_trip_is_over_frequency():
    s = Settings()
    rec = run_record(Scenario(Event("load_trip", 20, 400)), s, trace=False)
    m = rec["metrics"]
    assert rec["status_sim"] == "completed"
    assert m["extreme_hz"] > 60.05 and m["margin_hz"] > 0 and rec["dp_step_mw"] < 0


def test_governor_deadband_lowers_settling():
    base, db = Settings(), Settings()
    db.model.gov_deadband_hz = 0.036
    sc = Scenario(Event("gen_loss", 16, 600))
    m0 = evaluate(run(sc, base), base.criteria, T_EV)
    m1 = evaluate(run(sc, db), db.criteria, T_EV)
    assert 0.02 < m0.settle_hz - m1.settle_hz < 0.05


def _ibr_power_change(res):
    t, p = res.t, res.p_ibr_mw
    return p[-1] - p[np.searchsorted(t, T_EV) - 1]


def test_ibr_droop_steady_state_by_hand():
    """Over-frequency: dP = -(df - deadband) / f0 / droop * sum(S) of the IBRs."""
    s = Settings()
    s.model.ibr_support = "droop"
    units = ibr_units_for_step(4)
    r = run(Scenario(Event("load_trip", 20, 600), units), s)
    assert r.status == "completed"
    from freqresponse_screen.case import read_case
    g = read_case()["GENROU"]
    sn = float(g[g["bus"].isin(units)]["Sn"].sum())
    df = r.f_hz[-1] - 60.0
    hand = -(df - s.model.ibr_deadband_hz) / 60.0 / (s.model.ibr_droop_pct / 100) * sn
    assert _ibr_power_change(r) == pytest.approx(hand, rel=0.12)


def test_ibr_headroom_limits_upward_response():
    s = Settings()
    s.model.ibr_support, s.model.ibr_headroom = "droop", 0.02
    units = ibr_units_for_step(4)
    r = run(Scenario(Event("gen_loss", 16, 800), units), s)
    from freqresponse_screen.case import read_case
    g = read_case()["GENROU"]
    sn = float(g[g["bus"].isin(units)]["Sn"].sum())
    assert _ibr_power_change(r) <= 0.02 * sn * 1.05


def test_no_support_ibrs_hold_power_in_over_frequency():
    s = Settings()
    r = run(Scenario(Event("load_trip", 20, 400), ibr_units_for_step(2)), s)
    assert abs(_ibr_power_change(r)) < 10
