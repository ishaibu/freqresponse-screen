"""High bus voltage, local RoCoF, battery energy and the comparison of support options,
against hand calculations and independent methods."""

import csv
import json
import re
from types import SimpleNamespace

import numpy as np
import pytest

from freqresponse_screen import cli, dashboard, sfr
from freqresponse_screen import simulate as sim
from freqresponse_screen.busfreq import divider
from freqresponse_screen.case import max_load_trip_mw, read_case
from freqresponse_screen.metrics import battery_summary, bus_rocof, evaluate, max_window_rocof
from freqresponse_screen.scenario import Event, Scenario, ibr_units_for_step
from freqresponse_screen.screen import COMPARE_OPTIONS, compare_settings, default_compare, run_record, screen
from freqresponse_screen.settings import Criteria, ModelSettings, Settings
from freqresponse_screen.simulate import cumulative_mwh, run

T_EV = 1.0
F0 = 60.0
LOAD_TRIP = Scenario(Event("load_trip", 20, 600), ibr_units_for_step(7))


def S(**kw):
    s = Settings()
    for k, v in kw.items():
        setattr(s.model, k, v)
    return s.validate()


BATT = dict(ffr_mw=200.0, ffr_charge_mw=200.0, storage_mw=200.0)


# ---- settings ---------------------------------------------------------------------------
def test_new_defaults_and_validation():
    c, m = Criteria(), ModelSettings()
    assert (c.v_peak_watch_pu, c.v_peak_flag_pu, c.v_end_watch_pu, c.v_end_flag_pu) == (1.10, 1.20, 1.05, 1.10)
    assert m.battery_mwh == 0 and m.battery_hold_min == 15 and not m.battery_on
    for bad in (dict(battery_soc_pct=101), dict(battery_hold_min=0), dict(battery_mwh=-1), dict(battery_mwh=10)):
        with pytest.raises(ValueError):
            ModelSettings(**bad).validate()              # the last one: energy without a battery
    with pytest.raises(ValueError):
        Criteria(v_peak_watch_pu=1.3).validate()
    m = ModelSettings(ffr_mw=100, battery_mwh=800, battery_soc_pct=95)
    assert m.battery_available_mwh(True) == pytest.approx(40)
    assert m.battery_available_mwh(False) == pytest.approx(760)


# ---- energy arithmetic ------------------------------------------------------------------
def test_energy_by_hand():
    # 200 MW held for 60 s = 12,000 MW*s = 3.333 MWh
    t = np.linspace(0, 60, 601)
    assert cumulative_mwh(t, np.full_like(t, 200.0))[-1] == pytest.approx(200 * 60 / 3600)
    # a 0-200 MW ramp over 0.15 s = 15 MW*s
    assert cumulative_mwh([0, 0.15], [0, 200])[-1] == pytest.approx(15 / 3600)


def _fake(power, under=False, empty=None):
    t = np.linspace(0, 20, 2001)
    p = np.where(t > T_EV, power, 0.0)
    return SimpleNamespace(t=t, p_battery_mw=p, p_ffr_mw=p, p_storage_mw=None,
                           info={} if empty is None else {"battery_empty_s": empty},
                           scenario=Scenario(Event("gen_trip", 38) if under else Event("load_trip", 20, 600)))


@pytest.mark.parametrize("soc,status,minutes", [(95.0, "watch", 12.0), (93.75, "ok", 15.0), (50.0, "ok", 120.0)])
def test_hold_time_by_hand_charging(soc, status, minutes):
    """200 MW / 800 MWh: room = 800 x (1 - SOC); needs 200 x 15/60 = 50 MWh."""
    b = battery_summary(_fake(-200.0), ModelSettings(ffr_charge_mw=200, battery_mwh=800, battery_soc_pct=soc))
    assert b["charging"] and b["needed_mwh"] == pytest.approx(50)
    assert b["available_mwh"] == pytest.approx(800 * (1 - soc / 100))
    assert b["can_hold_min"] == pytest.approx(minutes, abs=0.01) and b["status"] == status


def test_hold_time_by_hand_discharging():
    b = battery_summary(_fake(200.0, under=True), ModelSettings(ffr_mw=200, battery_mwh=400, battery_soc_pct=10))
    assert not b["charging"] and b["available_mwh"] == pytest.approx(40)      # 400 x 10 %
    assert b["can_hold_min"] == pytest.approx(12) and b["status"] == "watch"


# ---- battery in the simulation ----------------------------------------------------------
@pytest.fixture(scope="module")
def battery_runs():
    s = S(**BATT)
    full = S(**BATT, battery_mwh=100.0, battery_soc_pct=99.5)
    room = S(**BATT, battery_mwh=800.0, battery_soc_pct=95.0)
    return {"s": s, "r": run(LOAD_TRIP, s), "full_s": full, "full": run(LOAD_TRIP, full),
            "room_s": room, "room": run(LOAD_TRIP, room)}


def test_battery_power_adds_up_and_matches_the_network(battery_runs):
    """FFR + storage = total, and the FFR power is the configured size x V/V0."""
    r, b = battery_runs["r"], battery_summary(battery_runs["r"], battery_runs["s"].model)
    assert b["peak_mw"] == pytest.approx(b["peak_ffr_mw"] + b["peak_storage_mw"], abs=0.11)
    v = r.v_bus_pu[:, list(r.bus_ids).index(16)]
    assert r.p_ffr_mw[-1] == pytest.approx(-200.0 * v[-1] / v[0], rel=1e-6)
    # energy by hand: FFR from trigger + 0.1 s over a 0.15 s staircase (mean delay 0.19 s) + storage
    t_full = 19.0 - r.info["ffr_trigger_time_s"] - 0.1 - 0.09
    mean_v = np.mean(v[r.t > T_EV + 1] / v[0])
    k = r.t >= T_EV
    hand = 200 * mean_v * t_full / 3600 + np.trapezoid(-r.p_storage_mw[k], r.t[k]) / 3600
    assert -b["energy_run_mwh"] == pytest.approx(hand, rel=0.01)


def test_energy_check_does_not_change_the_simulation(battery_runs):
    a, b = battery_runs["r"], battery_runs["room"]
    assert np.max(np.abs(a.f_hz - b.f_hz)) < 1e-9
    m = evaluate(b, Criteria(), T_EV, battery_runs["room_s"].model)
    assert m.battery_status == "watch" and any("can hold" in x for x in m.reasons)


def test_battery_runs_out(battery_runs):
    """0.5 MWh of room: identical until it is full, then no battery power and a higher frequency."""
    a, b, s = battery_runs["r"], battery_runs["full"], battery_runs["full_s"]
    te = b.info["battery_empty_s"]
    e = -cumulative_mwh(b.t, b.p_battery_mw)
    assert e[-1] == pytest.approx(0.5, abs=0.003)
    k = a.t < T_EV + te - 1e-6
    assert np.max(np.abs(np.interp(a.t[k], b.t, b.f_hz) - a.f_hz[k])) < 1e-6
    assert abs(b.p_battery_mw[-1]) < 0.01 and b.f_hz[-1] > a.f_hz[-1] + 0.1
    m = evaluate(b, Criteria(), T_EV, s.model)
    assert m.battery_status == "flag" and m.status == "flag"
    p = sfr.build(LOAD_TRIP, s)
    p["t_battery_off"] = te
    _, f = sfr.simulate(p, b.dp_step_mw, 19.0)
    assert f[-1] == pytest.approx(b.f_hz[-1], abs=0.05)


# ---- bus voltage ------------------------------------------------------------------------
def _volt_run(pre, peak, end):
    """Two buses; bus 1 stays at 1.00 pu, bus 2 follows pre -> peak (for 1 s) -> end."""
    t = np.linspace(0, 20, 2001)
    v2 = np.where(t < T_EV, pre, np.where(t < T_EV + 1, peak, end))
    return SimpleNamespace(status="completed", ok=True, t=t, f_hz=np.full_like(t, 60.0), info={},
                           scenario=Scenario(Event("load_trip", 20, 600)), dp_step_mw=-600.0, ek_mws=30000.0,
                           v_min_pu=np.ones_like(t), v_min_bus=np.ones_like(t), v_bus_pu=np.c_[np.ones_like(t), v2],
                           bus_ids=np.array([1, 2]), f_bus_hz=None)


@pytest.mark.parametrize("pre,peak,end,status", [
    (1.00, 1.09, 1.04, "ok"), (1.00, 1.11, 1.04, "watch"), (1.00, 1.21, 1.04, "flag"),
    (1.00, 1.08, 1.06, "watch"), (1.00, 1.15, 1.11, "flag"),
    (1.068, 1.07, 1.07, "ok"),            # already above 1.05 pu before the event, no real rise
])
def test_voltage_bands(pre, peak, end, status):
    m = evaluate(_volt_run(pre, peak, end), Criteria(), T_EV)
    assert m.voltage_status == status and m.status == status and m.freq_status == "ok"
    assert m.v_peak_pu == pytest.approx(peak) and m.v_peak_bus == 2
    assert m.v_peak_rise_pu == pytest.approx(peak - pre)
    assert m.v_above_watch_s == pytest.approx(1.0 if peak > 1.10 and end <= 1.10 else (19.0 if end > 1.10 else 0.0), abs=0.02)


def test_load_trip_raises_voltage_and_frequency_result_is_unchanged():
    r = run(LOAD_TRIP, S())
    m = evaluate(r, Criteria(), T_EV)
    assert m.extreme_hz == pytest.approx(60.635, abs=5e-4) and m.freq_status == "flag"       # as in 0.3.0
    assert m.v_peak_pu == pytest.approx(1.133, abs=2e-3) and m.v_peak_bus == 19 and m.voltage_status == "watch"
    # by hand from the raw array
    k = r.t >= T_EV
    assert m.v_peak_pu == r.v_bus_pu[k].max()
    assert max(r.bus_ids) == 39 and len(r.bus_ids) == 39


# ---- local bus frequency ------------------------------------------------------------------
def test_divider_rows_are_weighted_averages():
    sheets, buses = read_case(), list(range(1, 40))
    d = divider(sheets, list(range(30, 40)), buses)
    assert np.allclose(d.sum(axis=1), 1.0) and d.min() > -1e-12
    # Kirchhoff by hand at bus 38: one transformer to bus 29 and the machine's reactance
    ln = sheets["Line"]
    x = float(ln[(ln["bus1"] == 29) & (ln["bus2"] == 38)]["x"].iloc[0])
    g = sheets["GENROU"].set_index("bus").loc[38]
    yt, yg = 1 / x, float(g["Sn"]) / 100 / float(g["xd1"])
    unit = np.eye(10)[8]
    assert np.allclose(d[37], (yt * d[28] + yg * unit) / (yt + yg))
    # with one machine in service every bus has its speed
    assert np.allclose(divider(sheets, [39], buses), 1.0)


def test_bus_frequency_matches_bus_angles(monkeypatch):
    """Independent check: the bus frequency from the voltage angles, d(theta)/dt / (2 pi)."""
    cap, orig = {}, sim._series

    def series(system, var):
        if var is system.Bus.v:
            cap["a"] = orig(system, system.Bus.a)[:, :39]
        return orig(system, var)
    monkeypatch.setattr(sim, "_series", series)
    r = run(Scenario(Event("gen_loss", 16, 800), ibr_units_for_step(3)), S())
    a, t, w = np.unwrap(cap["a"], axis=0), r.t, 0.1
    g = np.arange(T_EV + 0.1, 8, 0.05)                       # after the angle step at the event

    def at(y, x):
        return np.array([np.interp(x, t, y[:, j]) for j in range(39)]).T
    f_angle = F0 + (at(a, g + w) - at(a, g)) / (2 * np.pi * w)
    f = r.f_bus_hz
    integral = np.vstack([np.zeros(39), np.cumsum(np.diff(t)[:, None] * (f[1:] + f[:-1]) / 2, axis=0)])
    f_div = (at(integral, g + w) - at(integral, g)) / w
    assert np.abs(f_angle - f_div).max() < 0.02 and np.abs(f_angle - f_div).mean() < 0.003


def test_local_rocof_bounds():
    r = run(Scenario(Event("gen_trip", 38)), S())
    m = evaluate(r, Criteria(), T_EV)
    rb = bus_rocof(r.t, r.f_bus_hz, T_EV, 0.5)
    j = int(rb.argmax())
    assert m.rocof_local_hz_s == pytest.approx(max_window_rocof(r.t, r.f_bus_hz[:, j], T_EV, 0.5))
    assert m.rocof_local_hz_s >= m.rocof_hz_s - 1e-9 and m.rocof_local_bus == r.bus_ids[j]
    # defaults unchanged since version 0.1
    assert m.extreme_hz == pytest.approx(59.769, abs=1e-3) and m.settle_hz == pytest.approx(59.797, abs=1e-3)
    assert m.status == "ok"


# ---- comparison of support options -------------------------------------------------------
def test_compare_settings():
    base = S(ibr_support="droop", ffr_mw=150.0, gov_headroom=0.1)
    s, lab = compare_settings(base, "none")
    assert s.model.ibr_support == "none" and not s.model.battery_on and lab == "No support"
    assert s.model.gov_headroom == 0.1                       # everything else unchanged
    s, lab = compare_settings(base, "ffr")
    assert (s.model.ffr_mw, s.model.ffr_charge_mw) == (150, 0) and lab == "150/0 MW FFR"
    s, lab = compare_settings(S(), "ffr_storage")
    assert (s.model.ffr_mw, s.model.ffr_charge_mw, s.model.storage_mw) == (200, 200, 200)
    assert lab == "200 MW FFR + 200 MW storage droop"
    assert compare_settings(S(ffr_mw=100, battery_mwh=50), "none")[0].model.battery_mwh == 0
    assert "ibr_droop" not in default_compare(0) and "ibr_droop" in default_compare(7)
    assert base.model.ffr_mw == 150 and set(default_compare(0)) <= set(COMPARE_OPTIONS)
    with pytest.raises(ValueError):
        screen(S(), compare=("none",), scans=False)


@pytest.fixture(scope="module")
def results():
    return screen(S(**BATT, battery_mwh=800.0, battery_soc_pct=95.0), main_event=Event("load_trip", 20, 600),
                  main_step=7, scans=False, compare=("none", "ffr_storage"))


def test_compare_equals_single_runs(results):
    none, both = (c["record"] for c in results["compare"])
    assert none["metrics"] == run_record(LOAD_TRIP, S())["metrics"]
    assert both["metrics"] == results["main"]["metrics"]
    assert both["battery"] == results["main"]["battery"]


def test_dashboard_and_csv(results, tmp_path):
    html = dashboard.render(results)
    for part in ("data-v='compare'", "Highest bus voltage", "data-mode='volts'", "class='vchart'",
                 "Battery energy check", "not one battery of either size"):
        assert part in html
    extra = json.loads(re.search(r"id='frs-extra'>(.*?)</script>", html, re.S).group(1))
    assert extra["lt_cap_mw"] == pytest.approx(max_load_trip_mw(read_case()), abs=0.1)
    out = tmp_path / "r.csv"
    cli._write_csv(results, out)
    rows = list(csv.DictReader(out.read_text(encoding="utf-8").splitlines()[1:]))
    assert len(rows) == 12 and rows[0]["voltage_result"] == "watch" and rows[0]["v_peak_bus"] == "19"
    assert float(rows[0]["battery_can_hold_min"]) == pytest.approx(11.0, abs=0.1)
    # the browser's CSV uses the same columns in the same order
    js = re.search(r"var out=\[\[(.*?)\]\];", html, re.S).group(1)
    assert re.findall(r"'([a-z0-9_]+)'", js) == list(rows[0])


def test_cli_options():
    p = cli.build_parser().parse_args(["run", "--ffr-mw", "200", "--battery-mwh", "400", "--battery-soc", "80",
                                       "--battery-hold", "30", "--v-peak-watch", "1.08", "--compare", "none", "ffr"])
    s = cli._settings(p)
    assert (s.model.battery_mwh, s.model.battery_soc_pct, s.model.battery_hold_min) == (400, 80, 30)
    assert s.criteria.v_peak_watch_pu == 1.08 and p.compare == ["none", "ffr"]
    assert cli.main(["run", "--battery-mwh", "400", "--no-scan", "--quiet"]) == 2      # no battery is on


def test_older_results_still_render(results):
    """A 0.3.0 results file has no voltage, battery or comparison data."""
    old = json.loads(json.dumps(results))
    old.pop("compare")
    for k in [k for k in old["settings"]["criteria"] if k.startswith("v_")]:
        old["settings"]["criteria"].pop(k)
    for k in [k for k in old["settings"]["model"] if k.startswith("battery_")]:
        old["settings"]["model"].pop(k)
    for r in [old["main"]] + old["unit_trips"]:
        for k in ("battery", "buses"):
            r.pop(k, None)
        for k in [k for k in r["metrics"] if k.startswith(("v_peak", "v_end_max", "v_end_rise", "rocof_local"))]:
            r["metrics"].pop(k)
    html = dashboard.render(old)
    assert "data-v='compare'" not in html and "Highest voltage at the end (pu)</option>" not in html


def test_print_and_reduced_motion_parts(results):
    html = dashboard.render(results)
    # the comparison is drawn at load and before printing, not only when its tab is opened
    assert "function redraw(all)" in html and html.count("compareView();") >= 3
    assert "beforeprint',function(){PRT=true;" in html and "if(RM||PRT) return;" in html   # final card values
    # trend lines stay visible without animation (reduced motion and print)
    assert html.count(".htrend .fl.draw{stroke-dasharray:none;stroke-dashoffset:0}") == 2


@pytest.mark.parametrize("devices", [dict(ffr_mw=200.0, ffr_charge_mw=200.0), dict(storage_mw=200.0), BATT])
def test_full_battery_gives_no_support(devices):
    """100 % charged when the load trips: no charging at all, so the zenith is that of no support."""
    s = S(**devices, battery_mwh=800.0, battery_soc_pct=100.0)
    r = run(LOAD_TRIP, s)
    m = evaluate(r, s.criteria, T_EV, s.model)
    p = 0.0 if r.p_battery_mw is None else np.abs(r.p_battery_mw).max()
    assert r.ok and p < 0.5
    assert m.extreme_hz == pytest.approx(60.635, abs=0.015)
    assert m.freq_status == "flag" and m.battery_status == "flag"


def test_empty_time_next_to_another_switching_time():
    from freqresponse_screen.case import snap_time
    assert snap_time(1.0001, [1.0, 1.266]) == 1.0 and snap_time(1.1, [1.0, 1.266]) == 1.1
    # room that ends a hair after an FFR step comes in (the first step charges 40 MW from t0)
    a = run(LOAD_TRIP, S(ffr_charge_mw=200.0))
    e = -cumulative_mwh(a.t, a.p_battery_mw)
    for extra in (1e-7, 1e-6, 1e-4):
        k = int(np.nonzero(e > 0)[0][0])
        s = S(ffr_charge_mw=200.0, battery_mwh=100.0, battery_soc_pct=100.0 - (e[k] + extra))
        b = run(LOAD_TRIP, s)
        assert b.ok and np.abs(b.p_battery_mw[-1] if b.p_battery_mw is not None else 0) < 0.5


def test_cards_follow_the_selected_event(results):
    html = dashboard.render(results)
    assert "id='kfor'" in html
    # cards are filled in one place only, and refreshed on every view change and selection
    assert html.count("kpis(rec)") == 2 and html.count("syncCards();") >= 4
