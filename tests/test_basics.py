"""Fast tests: settings, scenarios, case edits, metrics, low-order model, map."""

import numpy as np
import pytest

from freqresponse_screen import case, metrics, netmap, sfr
from freqresponse_screen.scenario import Event, Scenario, ibr_units_for_step
from freqresponse_screen.settings import Criteria, ModelSettings, Settings


# ---- settings and scenarios ---------------------------------------------------
def test_defaults_validate():
    s = Settings().validate()
    assert s.criteria.ufls_first_step_hz == 59.5 and s.criteria.overfreq_limit_hz == 60.5
    assert s.model.h39_mode == "standalone" and s.model.load_model == "constant_current"


def test_settings_from_dict_rejects_unknown():
    with pytest.raises(ValueError):
        Settings.from_dict({"criteria": {"nadir": 59}})
    with pytest.raises(ValueError):
        Settings.from_dict({"other": {}})
    s = Settings.from_dict({"criteria": {"ufls_first_step_hz": 59.3}, "model": {"ibr_support": "droop"}})
    assert s.criteria.ufls_first_step_hz == 59.3 and s.model.ibr_support == "droop"


@pytest.mark.parametrize("kw", [dict(ufls_first_step_hz=60.1), dict(overfreq_limit_hz=59.9),
                                dict(rocof_watch_hz_s=2.0), dict(rocof_window_s=5)])
def test_bad_criteria(kw):
    with pytest.raises(ValueError):
        Criteria(**kw).validate()


def test_bad_model_settings():
    with pytest.raises(ValueError):
        ModelSettings(h39_mode="big").validate()
    with pytest.raises(ValueError):
        ModelSettings(ibr_headroom=0.95).validate()


def test_events():
    with pytest.raises(ValueError):
        Event("gen_trip", 39)            # the external-system equivalent is never tripped
    with pytest.raises(ValueError):
        Event("gen_loss", 16, 0)
    with pytest.raises(ValueError):
        Scenario(Event("gen_trip", 38), (39,))
    with pytest.raises(ValueError):
        Scenario(Event("gen_trip", 38), (30, 30))
    assert Event("load_trip", 20, 300).under_frequency is False
    assert ibr_units_for_step(3) == (30, 31, 32)


# ---- case edits ---------------------------------------------------------------
def test_shipped_case_event_removed():
    sheets = case.read_case()
    removed = case.remove_events(sheets)
    assert removed, "the shipped case contains a generator trip at 12 s that must be removed"
    assert not any(k in sheets for k in case.EVENT_SHEETS)


def test_standalone_h39_is_fleet_average():
    sheets = case.read_case()
    h = case.fleet_average_h(sheets)
    # hand calculation: sum(H*S) / sum(S) over units 30-38 (machine base)
    g = sheets["GENROU"][sheets["GENROU"]["bus"] != 39]
    hand = float((g["M"] / 2 * g["Sn"]).sum() / g["Sn"].sum())
    assert h == pytest.approx(hand) and 3.0 < h < 3.3
    assert case.set_h39(sheets, "standalone") == pytest.approx(h)
    assert case.set_h39(case.read_case(), "as_published") == pytest.approx(50.0)


def test_ibr_replacement_removes_controls():
    sheets = case.read_case()
    syn = case.unit_row(sheets, 33)["idx"]
    info = case.replace_with_ibr(sheets, 33, ModelSettings())
    assert syn in info["removed"] and len(info["removed"]) == 4   # machine, governor, exciter, stabilizer
    assert (sheets["GENROU"]["bus"] != 33).all()
    assert (sheets["REGCA1"]["bus"] == 33).any()
    rep = sheets["REPCA1"].iloc[-1]
    assert rep["Fflag"] == 0


def test_droop_gain_on_system_base():
    sheets = case.read_case()
    m = ModelSettings(ibr_support="droop", ibr_droop_pct=5.0)
    case.replace_with_ibr(sheets, 30, m)
    rep = sheets["REPCA1"].iloc[-1]
    sn = float(sheets["REGCA1"].iloc[-1]["Sn"])
    assert rep["Fflag"] == 1 and rep["Dup"] == pytest.approx(20.0 * sn / 100.0)


def test_load_trip_cap():
    cap = case.max_load_trip_mw(case.read_case())
    assert 600 < cap < 700
    from freqresponse_screen.case import prepare_tables
    with pytest.raises(ValueError):
        prepare_tables(Scenario(Event("load_trip", 20, cap + 50)), ModelSettings())


# ---- metrics --------------------------------------------------------------------
def test_window_rocof_on_ramp():
    t = np.linspace(0, 10, 1001)
    f = np.where(t < 1, 60.0, 60.0 - 0.4 * (t - 1))
    f = np.maximum(f, 59.6)              # ramp for 1 s, then flat
    assert metrics.max_window_rocof(t, f, 1.0, 0.5) == pytest.approx(0.4, rel=1e-3)
    assert metrics.initial_rocof(t, f, 1.0) == pytest.approx(-0.4, rel=1e-3)


def test_hand_rocof():
    # 500 MW lost, 25,000 MW*s online, 60 Hz: 500 * 60 / 50,000 = 0.6 Hz/s falling
    assert metrics.hand_rocof(500, 25000, 60) == pytest.approx(-0.6)


class _Run:
    def __init__(self, f, under=True):
        self.t = np.linspace(0, 20, 2001)
        self.f_hz = f(self.t)
        self.ok, self.status, self.message = True, "completed", ""
        self.dp_step_mw, self.ek_mws = 500.0, 25000.0
        self.v_min_pu = np.full(self.t.size, 0.98)
        self.v_min_bus = np.full(self.t.size, 20)
        self.scenario = Scenario(Event("gen_loss", 16, 500) if under else Event("load_trip", 20, 500))


@pytest.mark.parametrize("nadir,status", [(59.80, "ok"), (59.60, "watch"), (59.45, "flag")])
def test_margin_status(nadir, status):
    shape = lambda t: np.where(t < 1, 60, np.maximum(60 - 0.2 * (t - 1), nadir))  # noqa: E731
    m = metrics.evaluate(_Run(shape), Criteria(), 1.0)
    assert m.margin_status == status
    assert m.extreme_hz == pytest.approx(nadir, abs=1e-6)


def test_rocof_status_and_low_voltage():
    run = _Run(lambda t: np.where(t < 1, 60, np.maximum(60 - 1.2 * (t - 1), 59.2)))  # 0.67 s ramp
    m = metrics.evaluate(run, Criteria(), 1.0)
    assert m.rocof_status == "flag" and m.status == "flag"
    run.v_min_pu[:] = 0.85
    assert any("Voltage" in r for r in metrics.evaluate(run, Criteria(), 1.0).reasons)


def test_not_solved():
    run = _Run(lambda t: 60 + 0 * t)
    run.ok, run.status, run.message = False, "sim_fail", "x"
    assert metrics.evaluate(run, Criteria(), 1.0).status == "not_solved"


# ---- low-order model: analytic checks -------------------------------------------
def _one_unit(**kw):
    u = dict(bus=1, sn=1000.0, h=5.0, r=0.05, t1=0.05, t2=1.0, t3=1.0, vmax=2.0, vmin=0.0,
             p0=0.5, db=0.0)
    u.update(kw)
    return {"units": [u], "ibrs": [], "ek": u["h"] * u["sn"], "f0": 60.0}


def test_sfr_settling_and_initial_slope():
    p = _one_unit()
    t, f = sfr.simulate(p, 100.0, t_end=30)
    # steady state: df = dP / (S / R) * f0 = 100 / (1000 / 0.05) * 60 = 0.3 Hz
    assert f[-1] == pytest.approx(59.7, abs=2e-3)
    # first instant: RoCoF = dP * f0 / (2 * H * S) = 100 * 60 / 10,000 = 0.6 Hz/s
    k = np.searchsorted(t, 0.01)
    assert (f[k] - 60) / t[k] == pytest.approx(-0.6, rel=0.05)


def test_sfr_deadband_shifts_settling():
    t, f = sfr.simulate(_one_unit(db=0.036 / 60), 100.0, t_end=30)
    assert f[-1] == pytest.approx(59.7 - 0.036, abs=3e-3)


# ---- map ------------------------------------------------------------------------
def test_every_bus_has_a_position():
    buses = {int(b) for b in case.read_case()["Bus"]["idx"]}
    assert buses == set(netmap.positions())
    svg = netmap.render_svg()
    assert svg.count("class='bus'") + svg.count("class='bus unit'") == 39
    assert svg.count("class='bus unit'") == 10                    # the ten machines
    assert svg.count("stroke-dasharray='5 4'") == int(case.read_case()["Line"]["trans"].sum())
