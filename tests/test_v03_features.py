"""Two-way fast frequency response (FFR) and battery storage droop, against hand
calculations and the low-order model."""

import json

import numpy as np
import pytest

from freqresponse_screen import cli, sfr
from freqresponse_screen.metrics import evaluate
from freqresponse_screen.scenario import Event, Scenario
from freqresponse_screen.settings import ModelSettings, Settings
from freqresponse_screen.simulate import run

T_EV = 1.0
F0 = 60.0


def S(**kw):
    s = Settings()
    for k, v in kw.items():
        setattr(s.model, k, v)
    return s.validate()


def droop_mw(df_hz, rating_mw, droop_pct=5.0, db_hz=0.036):
    """Hand storage droop output (MW, + discharge): -(|df| - db)/(R f0) x rating."""
    mag = max(abs(df_hz) - db_hz, 0.0) / (droop_pct / 100 * F0) * rating_mw
    return -np.sign(df_hz) * mag


# ---- settings ------------------------------------------------------------------------
def test_settings_validation_and_defaults():
    m = ModelSettings()
    assert m.ffr_charge_mw == 0 and m.storage_mw == 0 and not m.storage_on
    assert m.ffr_over_trigger_hz == 60.2
    with pytest.raises(ValueError):
        ModelSettings(ffr_over_trigger_hz=59.9).validate()
    with pytest.raises(ValueError):
        ModelSettings(storage_droop_pct=0.5).validate()
    with pytest.raises(ValueError):
        ModelSettings(storage_mw=-5).validate()
    m = ModelSettings(storage_mw=200)
    assert m.storage_cmw == 200 and m.storage_rating_mw == 200 and m.storage_on
    m = ModelSettings(storage_mw=200, storage_charge_mw=50)
    assert m.storage_cmw == 50 and m.storage_rating_mw == 200
    m = ModelSettings(storage_charge_mw=80)            # charge-only storage
    assert m.storage_on and m.storage_rating_mw == 80
    Settings.from_dict({"model": {"ffr_charge_mw": 100, "storage_mw": 50}})


# ---- two-way FFR ----------------------------------------------------------------------
@pytest.fixture(scope="module")
def charge_pair():
    sc = Scenario(Event("load_trip", 20, 600))
    s0, s1 = S(), S(ffr_charge_mw=200, ffr_over_trigger_hz=60.1)
    return sc, s1, run(sc, s0), run(sc, s1)


def test_charge_identical_before_trigger(charge_pair):
    _, s1, r0, r1 = charge_pair
    assert r1.info["ffr_triggered"] is True
    tc = T_EV + r1.info["ffr_trigger_time_s"]
    k = r0.t < tc + s1.model.ffr_delay_s - 1e-6
    assert np.max(np.abs(np.interp(r0.t[k], r1.t, r1.f_hz) - r0.f_hz[k])) < 1e-6
    # the trigger is where the run without FFR first rises above 60.1 Hz
    assert np.interp(tc, r0.t, r0.f_hz) == pytest.approx(60.1, abs=1e-3)


def test_charge_lowers_zenith_and_settling(charge_pair):
    _, s1, r0, r1 = charge_pair
    m0, m1 = evaluate(r0, s1.criteria, T_EV), evaluate(r1, s1.criteria, T_EV)
    assert m1.extreme_hz < m0.extreme_hz - 0.02
    # steady state by hand: the rise shrinks by about (|dP| - P_charge) / |dP|
    hand = (abs(r0.dp_step_mw) - 200.0) / abs(r0.dp_step_mw)
    assert (m1.settle_hz - F0) / (m0.settle_hz - F0) == pytest.approx(hand, abs=0.05)


def test_charge_matches_low_order_model(charge_pair):
    sc, s1, _, r1 = charge_pair
    m1 = evaluate(r1, s1.criteria, T_EV)
    t, f = sfr.simulate(sfr.build(sc, s1), r1.dp_step_mw, 19.0)
    assert f[-1] == pytest.approx(m1.settle_hz, abs=0.03)
    dev_a, dev_s = m1.extreme_hz - F0, f.max() - F0
    assert 0.6 * dev_s < dev_a <= 1.05 * dev_s


def test_charge_not_triggered_below_over_trigger():
    r = run(Scenario(Event("load_trip", 20, 100)), S(ffr_charge_mw=200))
    assert r.info["ffr_triggered"] is False
    assert r.f_hz.max() < 60.2


def test_charge_ignored_for_under_frequency():
    r = run(Scenario(Event("gen_trip", 38)), S(ffr_charge_mw=200))
    assert "ffr_triggered" not in r.info and r.ok


# ---- storage droop ----------------------------------------------------------------------
@pytest.fixture(scope="module")
def storage_runs():
    up, dn = Scenario(Event("gen_trip", 38)), Scenario(Event("load_trip", 20, 600))
    s = S(storage_mw=200)
    return {"s": s, "up0": run(up, S()), "up": run(up, s), "dn0": run(dn, S()), "dn": run(dn, s),
            "dn_lim": run(dn, S(storage_mw=200, storage_charge_mw=3))}


def test_storage_output_by_hand_both_directions(storage_runs):
    for key in ("up", "dn"):
        r = storage_runs[key]
        assert r.ok and r.p_storage_mw is not None
        assert r.p_storage_mw[0] == pytest.approx(0.0, abs=0.05)          # idle before the event
        hand = droop_mw(r.f_hz[-1] - F0, 200.0)
        assert r.p_storage_mw[-1] == pytest.approx(hand, rel=0.03)
    assert storage_runs["up"].p_storage_mw[-1] > 5          # discharges after a unit trip
    assert storage_runs["dn"].p_storage_mw[-1] < -5         # charges after a load trip


def test_storage_moves_frequency_the_right_way(storage_runs):
    c = storage_runs["s"].criteria
    up0, up = evaluate(storage_runs["up0"], c, T_EV), evaluate(storage_runs["up"], c, T_EV)
    dn0, dn = evaluate(storage_runs["dn0"], c, T_EV), evaluate(storage_runs["dn"], c, T_EV)
    assert up.extreme_hz > up0.extreme_hz and up.settle_hz > up0.settle_hz
    assert dn.extreme_hz < dn0.extreme_hz and dn.settle_hz < dn0.settle_hz
    # settling shift by hand: storage MW / the system's effective gain (dP / df)
    for r0, r1 in ((storage_runs["up0"], storage_runs["up"]), (storage_runs["dn0"], storage_runs["dn"])):
        beta = abs(r0.dp_step_mw / (r0.f_hz[-1] - F0))
        shift = abs(r1.f_hz[-1] - r0.f_hz[-1])
        assert shift == pytest.approx(abs(r1.p_storage_mw[-1]) / beta, rel=0.15)


def test_storage_charge_limit(storage_runs):
    r = storage_runs["dn_lim"]
    assert r.p_storage_mw.min() == pytest.approx(-3.0, abs=0.15)


def test_storage_matches_low_order_model(storage_runs):
    s = storage_runs["s"]
    for key, sc in (("up", Scenario(Event("gen_trip", 38))),
                    ("dn", Scenario(Event("load_trip", 20, 600)))):
        r = storage_runs[key]
        t, f = sfr.simulate(sfr.build(sc, s), r.dp_step_mw, 19.0)
        assert f[-1] == pytest.approx(r.f_hz[-1], abs=0.03)


def test_tiny_storage_changes_nothing():
    sc = Scenario(Event("gen_trip", 38))
    r0, r1 = run(sc, S()), run(sc, S(storage_mw=1))
    m0, m1 = evaluate(r0, Settings().criteria, T_EV), evaluate(r1, Settings().criteria, T_EV)
    assert m1.extreme_hz == pytest.approx(m0.extreme_hz, abs=1e-3)
    assert m1.settle_hz == pytest.approx(m0.settle_hz, abs=1e-3)
    # the storage plant's own bus is not part of the voltage check
    assert r1.v_min_pu[-1] == pytest.approx(r0.v_min_pu[-1], abs=2e-3)
    assert int(r1.v_min_bus[-1]) < 9000


# ---- low-order model: analytic checks --------------------------------------------------
def _one_unit():
    u = dict(bus=1, sn=1000.0, h=5.0, r=0.05, t1=0.05, t2=1.0, t3=1.0, vmax=2.0, vmin=0.0,
             p0=0.5, db=0.0)
    return {"units": [u], "ibrs": [], "ek": u["h"] * u["sn"], "f0": F0}


def test_sfr_two_way_ffr_analytic():
    p = _one_unit()
    p["ffr"] = dict(mw=-40.0, trigger=60.1, above=True, delay=0.1, ramp=0.15)
    t, f = sfr.simulate(p, -100.0, t_end=30)
    # 60 MW of the 100 MW surplus left for the governor: 60 / 1000 x 0.05 x 60 Hz
    assert f[-1] == pytest.approx(F0 + 60 / 1000 * 0.05 * 60, abs=2e-3)


def test_sfr_storage_limits_analytic():
    p = _one_unit()
    # storage gain = governor gain; charge limit 10 MW binds
    p["ibrs"] = [dict(sn=1000.0, k=20.0, tau=1.0, up=500.0, dn=10.0, db=0.0)]
    t, f = sfr.simulate(p, -100.0, t_end=40)
    assert f[-1] == pytest.approx(F0 + 90 / 1000 * 0.05 * 60, abs=2e-3)
    t, f = sfr.simulate(p, 100.0, t_end=40)                       # discharge not limited: halves
    assert f[-1] == pytest.approx(F0 - 50 / 1000 * 0.05 * 60, abs=2e-3)


# ---- render: friendly errors ------------------------------------------------------------
def test_render_missing_or_bad_file(tmp_path, capsys):
    assert cli.main(["render", str(tmp_path / "nope.json")]) == 2
    assert "not found" in capsys.readouterr().err
    bad = tmp_path / "bad.json"
    bad.write_text("not json")
    assert cli.main(["render", str(bad)]) == 2
    other = tmp_path / "other.json"
    other.write_text(json.dumps({"a": 1}))
    assert cli.main(["render", str(other)]) == 2
    assert "not a FreqResponse-Screen" in capsys.readouterr().err


def test_storage_with_ibrs_in_service():
    """Storage alongside replaced units (their plants refer to generators by number)."""
    from freqresponse_screen.scenario import ibr_units_for_step
    r = run(Scenario(Event("gen_loss", 16, 800), ibr_units_for_step(5)), S(storage_mw=200))
    assert r.ok
    assert r.p_storage_mw[-1] == pytest.approx(droop_mw(r.f_hz[-1] - F0, 200.0), rel=0.03)
    assert r.p_ibr_mw is not None and abs(r.p_ibr_mw[0]) > 1000      # IBR total excludes storage


def test_storage_no_sustained_oscillation_at_high_ibr_share():
    """At about 72 % IBR share the storage plant settles without a ripple
    (the voltage-control example gains in Q-control mode left one of ~2 mHz)."""
    from freqresponse_screen.scenario import ibr_units_for_step
    r = run(Scenario(Event("load_trip", 20, 600), ibr_units_for_step(7)), S(storage_mw=200))
    k = r.t > T_EV + 12
    f, n = r.f_hz[k], 60
    ripple = f[n:-n] - np.convolve(f, np.ones(n) / n, mode="same")[n:-n]
    assert np.abs(ripple).max() < 2e-4                    # Hz
    assert r.p_storage_mw[-1] == pytest.approx(droop_mw(r.f_hz[-1] - F0, 200.0), rel=0.02)
