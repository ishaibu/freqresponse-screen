"""0.4.1: longest time above the peak watch voltage, and bus names on the voltage curves."""
from types import SimpleNamespace

import numpy as np
import pytest

from freqresponse_screen.cli import EXTRA_COLS
from freqresponse_screen.metrics import evaluate, time_above
from freqresponse_screen.scenario import Event, Scenario, ibr_units_for_step
from freqresponse_screen.screen import _runs, run_record
from freqresponse_screen.settings import Criteria, Settings

T_EV = 1.0


def _expand(runs, n):
    out, k = [], -1
    for i in range(n):
        if k + 1 < len(runs) and runs[k + 1][0] == i:
            k += 1
        out.append(runs[k][1])
    return out


def test_time_above_by_hand():
    t = np.array([0.0, 1.0, 2.0, 3.0, 4.0])
    v = np.array([[1.0, 1.2], [1.2, 1.2], [1.2, 1.0], [1.0, 1.2], [1.0, 1.2]])
    # column 1: half of 0-1, all of 1-2, half of 2-3; column 2: 0-1, half of 1-2, half of 2-3, 3-4
    assert time_above(t, v, 1.1) == pytest.approx([2.0, 3.0])
    assert time_above(t, v, 1.3) == pytest.approx([0.0, 0.0])
    assert time_above(t, v, 1.2) == pytest.approx([0.0, 0.0])        # at the limit is not above it


@pytest.mark.parametrize("limit,sec,bus", [(1.10, 5.0, 2), (1.30, 0.0, None)])
def test_longest_time_is_not_always_the_peak_bus(limit, sec, bus):
    """Bus 1 has the highest peak for 0.1 s; bus 2 stays at 1.12 pu for 5 s."""
    t = np.linspace(0, 20, 2001)
    v = np.c_[np.where((t >= T_EV) & (t < T_EV + 0.1), 1.15, 1.0),
              np.where((t >= 3) & (t < 8), 1.12, 1.0)]
    r = SimpleNamespace(status="completed", ok=True, t=t, f_hz=np.full_like(t, 60.0), info={},
                        scenario=Scenario(Event("load_trip", 20, 600)), dp_step_mw=-600.0,
                        ek_mws=30000.0, v_min_pu=np.ones_like(t), v_min_bus=np.ones_like(t),
                        v_bus_pu=v, bus_ids=np.array([1, 2]), f_bus_hz=None)
    m = evaluate(r, Criteria(v_peak_watch_pu=limit, v_peak_flag_pu=1.4), T_EV)
    assert m.v_peak_bus == 1 and m.v_peak_pu == pytest.approx(1.15)
    assert m.v_above_longest_s == pytest.approx(sec, abs=0.02) and m.v_above_longest_bus == bus
    assert m.v_above_watch_s == pytest.approx(0.1 if bus else 0.0, abs=0.02)


def test_bus_runs():
    assert _runs([6, 6, 19, 19, 6]) == [[0, 6], [2, 19], [4, 6]]
    assert _expand(_runs([6, 6, 19, 19, 6]), 5) == [6, 6, 19, 19, 6]


@pytest.fixture(scope="module")
def load_trip():
    return run_record(Scenario(Event("load_trip", 20, 600), ibr_units_for_step(7)), Settings())


def test_load_trip_600_mw(load_trip):
    m, b, tr = load_trip["metrics"], load_trip["buses"], load_trip["trace"]
    # 0.4.0 results, unchanged
    assert m["extreme_hz"] == pytest.approx(60.635, abs=5e-4) and m["status"] == "flag"
    assert m["v_peak_bus"] == 19 and m["v_peak_pu"] == pytest.approx(1.133, abs=2e-3)
    assert m["v_above_watch_s"] == pytest.approx(0.06, abs=0.02)
    # new: another bus stays above the value much longer
    assert m["v_above_longest_bus"] == 29 and m["v_above_longest_s"] == pytest.approx(2.87, abs=0.05)
    assert max(b["above_s"]) == pytest.approx(m["v_above_longest_s"], abs=0.006)
    assert b["bus"][int(np.argmax(b["above_s"]))] == 29
    assert not any("longest" in x for x in m["reasons"])
    # the stored curve is the voltage at each instant, with the bus that has it
    n = len(tr["t"])
    hi, lo = _expand(tr["vxb"], n), _expand(tr["vb"], n)
    k = tr["t"].index(3.0)
    assert hi[k] == 29 and tr["vx"][k] == pytest.approx(1.110, abs=1e-3)
    assert set(hi) | set(lo) <= set(range(1, 40))
    assert max(tr["vx"]) <= m["v_peak_pu"] + 1e-4


def test_csv_columns_are_added_at_the_end(load_trip):
    names = [n for n, _ in EXTRA_COLS]
    assert names[-3:] == ["battery_can_hold_min", "v_above_longest_s", "v_above_longest_bus"]
    row = {n: f(load_trip) for n, f in EXTRA_COLS}
    assert row["v_above_longest_bus"] == 29
