"""Governor headroom, load damping and fast frequency response (FFR) against
hand calculations and the low-order model."""

import numpy as np
import pytest

from freqresponse_screen import case, sfr
from freqresponse_screen.metrics import evaluate
from freqresponse_screen.scenario import Event, Scenario, ibr_units_for_step
from freqresponse_screen.settings import ModelSettings, Settings
from freqresponse_screen.simulate import run

T_EV = 1.0


def S(**kw):
    s = Settings()
    for k, v in kw.items():
        setattr(s.model, k, v)
    return s.validate()


def beta_mw_per_pu(sheets, online_buses):
    """Governor gain: sum of Sn / R over the governors in service (MW per pu)."""
    g = sheets["GENROU"]
    gov = sheets["TGOV1N"].set_index("syn")
    tot = 0.0
    for _, r in g.iterrows():
        if int(r["bus"]) in online_buses:
            tot += float(r["Sn"]) / float(gov.loc[r["idx"], "R"])
    return tot


# ---- defaults keep version 0.1 results ---------------------------------------
def test_defaults_keep_v01_results():
    r = run(Scenario(Event("gen_trip", 38)), Settings())
    m = evaluate(r, Settings().criteria, T_EV)
    assert m.extreme_hz == pytest.approx(59.769, abs=6e-4)
    assert m.settle_hz == pytest.approx(59.797, abs=6e-4)


def test_settings_validation():
    with pytest.raises(ValueError):
        ModelSettings(load_damping=9).validate()
    with pytest.raises(ValueError):
        ModelSettings(ffr_trigger_hz=60.2).validate()
    with pytest.raises(ValueError):
        ModelSettings(gov_headroom=1.5).validate()
    ModelSettings(gov_headroom=-1, load_damping=1, ffr_mw=100).validate()


# ---- governor headroom ---------------------------------------------------------
def test_headroom_sets_valve_limit_by_hand():
    sheets = case.read_case()
    out = case.apply_governor_headroom(sheets, 0.05, Event("gen_trip", 38))
    g = sheets["GENROU"]
    sn30 = float(g.loc[g["bus"] == 30, "Sn"].iloc[0])
    hand = case.unit_dispatch_mw(sheets, 30) / sn30 + 0.05
    assert out[30][1] == pytest.approx(min(out[30][0], hand))
    # load trip: generator 39 also serves the large load before the event
    sheets2 = case.read_case()
    out2 = case.apply_governor_headroom(sheets2, 0.05, Event("load_trip", 20, 300))
    assert out2[39][1] > out[39][1]


def test_ample_headroom_changes_nothing():
    """10 % headroom is far more than a 400 MW loss needs (about 3 % per unit)."""
    sc = Scenario(Event("gen_loss", 16, 400))
    m0 = evaluate(run(sc, S()), Settings().criteria, T_EV)
    m1 = evaluate(run(sc, S(gov_headroom=0.10)), Settings().criteria, T_EV)
    assert m1.settle_hz == pytest.approx(m0.settle_hz, abs=2e-3)


def test_scarce_headroom_matches_low_order_model():
    """1 % headroom with 2 %/% load damping: governors saturate and load damping
    carries the rest. ANDES and the independent model must agree on settling."""
    s = S(gov_headroom=0.01, load_damping=2.0)
    sc = Scenario(Event("gen_loss", 16, 400))
    r = run(sc, s)
    m = evaluate(r, s.criteria, T_EV)
    t, f = sfr.simulate(sfr.build(sc, s), r.dp_step_mw, 19.0)
    assert m.settle_hz < 59.85                       # far lower than with ample headroom
    assert f[-1] == pytest.approx(m.settle_hz, abs=0.05)


# ---- load damping ----------------------------------------------------------------
def test_load_damping_settling_ratio_by_hand():
    """Steady state: df = dP / (beta + D). With damping, the deviation shrinks by
    beta / (beta + D), D = d * P_load (MW per pu)."""
    sc = Scenario(Event("gen_loss", 16, 600))
    m0 = evaluate(run(sc, S()), Settings().criteria, T_EV)
    r1 = run(sc, S(load_damping=1.0))
    m1 = evaluate(r1, Settings().criteria, T_EV)
    sheets = case.read_case()
    beta = beta_mw_per_pu(sheets, set(range(30, 40)))
    d_tot = 1.0 * case.total_load_mw(sheets)
    assert r1.info["load_damping_mw_per_pu"] == pytest.approx(d_tot)
    ratio = (60 - m1.settle_hz) / (60 - m0.settle_hz)
    assert ratio == pytest.approx(beta / (beta + d_tot), abs=0.01)


def test_load_damping_spread_over_machines_in_service():
    sheets = case.read_case()
    case.remove_events(sheets)
    tog = [("GENROU", str(case.unit_row(sheets, 38)["idx"]), 1.0)]
    total = case.apply_load_damping(sheets, 1.5, tog)
    g = sheets["GENROU"]
    on = g["bus"] != 38
    assert float((g.loc[on, "D"] * g.loc[on, "Sn"]).sum()) == pytest.approx(total)
    assert float(g.loc[~on, "D"].iloc[0]) == 0.0


# ---- fast frequency response -------------------------------------------------------
@pytest.fixture(scope="module")
def ffr_pair():
    sc = Scenario(Event("gen_loss", 16, 800), ibr_units_for_step(5))
    s0, s1 = S(), S(ffr_mw=200)
    return sc, s1, run(sc, s0), run(sc, s1)


def test_ffr_identical_before_trigger(ffr_pair):
    _, s1, r0, r1 = ffr_pair
    assert r1.info["ffr_triggered"] is True
    tc = T_EV + r1.info["ffr_trigger_time_s"]
    start = tc + s1.model.ffr_delay_s
    k = r0.t < start - 1e-6
    f1 = np.interp(r0.t[k], r1.t, r1.f_hz)
    assert np.max(np.abs(f1 - r0.f_hz[k])) < 1e-6
    # the trigger time is where the run without FFR first falls below the trigger
    assert np.interp(tc, r0.t, r0.f_hz) == pytest.approx(s1.model.ffr_trigger_hz, abs=1e-3)


def test_ffr_raises_nadir_and_settling(ffr_pair):
    _, s1, r0, r1 = ffr_pair
    m0 = evaluate(r0, s1.criteria, T_EV)
    m1 = evaluate(r1, s1.criteria, T_EV)
    assert m1.extreme_hz > m0.extreme_hz + 0.05
    # steady state by hand: the deviation shrinks by about (dP - P_ffr) / dP
    hand = (r0.dp_step_mw - 200.0) / r0.dp_step_mw
    ratio = (60 - m1.settle_hz) / (60 - m0.settle_hz)
    assert ratio == pytest.approx(hand, abs=0.05)


def test_ffr_matches_low_order_model(ffr_pair):
    sc, s1, _, r1 = ffr_pair
    m1 = evaluate(r1, s1.criteria, T_EV)
    t, f = sfr.simulate(sfr.build(sc, s1), r1.dp_step_mw, 19.0)
    assert f[-1] == pytest.approx(m1.settle_hz, abs=0.03)
    dev_a, dev_s = 60 - m1.extreme_hz, 60 - f.min()
    assert 0.6 * dev_s < dev_a <= 1.05 * dev_s


def test_ffr_not_triggered_above_trigger():
    sc = Scenario(Event("gen_loss", 16, 200))
    r = run(sc, S(ffr_mw=200))
    assert r.info["ffr_triggered"] is False
    m = evaluate(r, Settings().criteria, T_EV)
    assert m.extreme_hz > 59.8


def test_ffr_ignored_for_over_frequency():
    r = run(Scenario(Event("load_trip", 20, 300)), S(ffr_mw=200))
    assert "ffr_triggered" not in r.info and r.ok


# ---- low-order model: analytic checks of the new terms --------------------------------
def _one_unit(**kw):
    u = dict(bus=1, sn=1000.0, h=5.0, r=0.05, t1=0.05, t2=1.0, t3=1.0, vmax=2.0, vmin=0.0,
             p0=0.5, db=0.0)
    u.update(kw)
    return {"units": [u], "ibrs": [], "ek": u["h"] * u["sn"], "f0": 60.0}


def test_sfr_damping_and_headroom_analytic():
    p = _one_unit()
    p["damp"] = 20000.0            # MW per pu, equal to the governor gain 1000 / 0.05
    t, f = sfr.simulate(p, 100.0, t_end=30)
    assert f[-1] == pytest.approx(60 - 0.15, abs=2e-3)      # half the 0.3 Hz deviation
    p = _one_unit(vmax=0.55)       # 5 % headroom = 50 MW; the other 50 MW from damping
    p["damp"] = 20000.0
    t, f = sfr.simulate(p, 100.0, t_end=60)
    assert f[-1] == pytest.approx(60 - 50 / 20000 * 60, abs=3e-3)


def test_sfr_ffr_analytic():
    p = _one_unit()
    p["ffr"] = dict(mw=40.0, trigger=59.9, delay=0.1, ramp=0.15)
    t, f = sfr.simulate(p, 100.0, t_end=30)
    assert f[-1] == pytest.approx(60 - 60 / 1000 * 0.05 * 60, abs=2e-3)   # 60 MW left for governors
