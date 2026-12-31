"""Frequency-response metrics and screening status for one run.

All metrics use the center-of-inertia (COI) frequency after the event.

* Nadir (under-frequency events) or zenith (over-frequency events): the lowest
  or highest frequency after the event, and when it occurs.
* RoCoF: the largest average rate of change of frequency over any window of
  `rocof_window_s` that starts at or after the event (absolute value, Hz/s).
* Initial RoCoF: the slope over the first 50 ms after the event, compared with
  the swing-equation hand estimate dP * f0 / (2 * Ek).
* Settling frequency: the mean frequency over the last 2 s of the run. It is
  marked "still moving" if frequency changed by more than 0.01 Hz over the
  last 5 s.
* Bus voltages: the highest voltage at any network bus after the event, and the
  highest at the end of the run. Some buses of the case sit above 1.05 pu before
  any event, so the end check counts only buses that rose by more than 0.01 pu.
* Local RoCoF: the RoCoF definition above, applied to each bus frequency (see
  `busfreq.py`). Reported for information; it does not change the result.
* Battery energy: power times time, and how long the battery can hold its
  end-of-run power with the energy (or room) it has.
* Margin: nadir - first UFLS step (under-frequency) or over-frequency limit -
  zenith (over-frequency). Negative means the threshold was crossed. The tool
  does not model UFLS action itself.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .settings import Criteria

STATUS_ORDER = ("ok", "watch", "flag", "not_solved")
INITIAL_WINDOW_S = 0.05
SETTLE_AVG_S = 2.0
SETTLE_CHECK_S = 5.0
SETTLE_TOL_HZ = 0.01
#: A bus voltage below this at the end of the run is reported (the frequency
#: result is then influenced by depressed voltage and load response).
LOW_V_PU = 0.90
#: End-of-run high-voltage check: only buses that rose more than this count.
V_RISE_PU = 0.01


@dataclass
class Metrics:
    status: str                 # ok / watch / flag / not_solved
    reasons: list
    extreme_hz: float | None = None      # nadir or zenith
    t_extreme_s: float | None = None     # time from the event to the extreme
    rocof_hz_s: float | None = None
    rocof_initial_hz_s: float | None = None
    rocof_hand_hz_s: float | None = None
    settle_hz: float | None = None
    settled: bool | None = None
    margin_hz: float | None = None
    margin_status: str | None = None
    rocof_status: str | None = None
    v_end_min_pu: float | None = None
    v_end_min_bus: int | None = None
    #: Result of the frequency checks alone (margin, RoCoF, low voltage at the
    #: end): what `status` was before version 0.4.0.
    freq_status: str | None = None
    voltage_status: str | None = None
    v_peak_pu: float | None = None
    v_peak_bus: int | None = None
    t_v_peak_s: float | None = None
    v_peak_rise_pu: float | None = None      # above the same bus's pre-event voltage
    v_above_watch_s: float | None = None     # total time that bus spends above the peak watch value
    v_end_max_pu: float | None = None
    v_end_max_bus: int | None = None
    v_end_rise_pu: float | None = None       # above the same bus's pre-event voltage
    rocof_local_hz_s: float | None = None
    rocof_local_bus: int | None = None
    battery_status: str | None = None
    #: Longest total time any network bus spends above the peak watch value, and that
    #: bus. Often not the bus with the highest peak. The bus is None when no bus is above.
    v_above_longest_s: float | None = None
    v_above_longest_bus: int | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def worst(*statuses) -> str:
    s = [x for x in statuses if x]
    return max(s, key=STATUS_ORDER.index) if s else "ok"


def max_window_rocof(t, f, t_event, window_s):
    """Largest |f(t + W) - f(t)| / W for windows starting at or after the event."""
    t = np.asarray(t, float)
    f = np.asarray(f, float)
    if t[-1] - t_event < window_s:
        return None
    dt = min(0.005, window_s / 10)
    grid = np.arange(t_event, t[-1] - window_s + 1e-12, dt)
    a = np.interp(grid, t, f)
    b = np.interp(grid + window_s, t, f)
    return float(np.max(np.abs(b - a)) / window_s)


def initial_rocof(t, f, t_event, span=INITIAL_WINDOW_S):
    """Least-squares slope of f over (t_event, t_event + span]."""
    t = np.asarray(t, float)
    sel = (t > t_event + 1e-9) & (t <= t_event + span + 1e-9)
    if sel.sum() < 2:
        return None
    return float(np.polyfit(t[sel], np.asarray(f, float)[sel], 1)[0])


def hand_rocof(dp_mw, ek_mws, f0):
    """Swing equation at the first instant: RoCoF = -dP * f0 / (2 * Ek).

    dp_mw: increase in electrical power demanded from the machines in service
    (positive for a loss of generation). Ek = sum of H * S of the machines in
    service after the event (MW*s). Returns Hz/s (negative = falling)."""
    if ek_mws <= 0:
        return None
    return -float(dp_mw) * f0 / (2.0 * float(ek_mws))


def bus_rocof(t, f_bus, t_event, window_s):
    """`max_window_rocof` for every column of f_bus (time x bus)."""
    t = np.asarray(t, float)
    if t[-1] - t_event < window_s:
        return None
    dt = min(0.005, window_s / 10)
    grid = np.arange(t_event, t[-1] - window_s + 1e-12, dt)
    return np.array([np.max(np.abs(np.interp(grid + window_s, t, col) - np.interp(grid, t, col)))
                     for col in np.asarray(f_bus, float).T]) / window_s


def time_above(t, v, limit) -> np.ndarray:
    """Total time (s) each column of v (time x buses) spends above the limit. An
    interval counts fully when both of its ends are above the limit, half when one is."""
    above = (v > limit).astype(float)
    return np.sum(np.diff(t)[:, None] * (above[1:] + above[:-1]) / 2.0, axis=0)


def _voltage(run, criteria, t_event, m) -> None:
    v, ids, t = run.v_bus_pu, run.bus_ids, run.t
    post = t >= t_event
    pre, end, vp = v[0], v[-1], v[post]
    j = int(vp.max(axis=0).argmax())
    i = int(vp[:, j].argmax())
    m.v_peak_pu, m.v_peak_bus = float(vp[i, j]), int(ids[j])
    m.t_v_peak_s = float(t[post][i] - t_event)
    m.v_peak_rise_pu = float(vp[i, j] - pre[j])
    ta = time_above(t[post], vp, criteria.v_peak_watch_pu)
    m.v_above_watch_s = float(ta[j])
    n = int(ta.argmax())
    m.v_above_longest_s = float(ta[n])
    m.v_above_longest_bus = int(ids[n]) if ta[n] > 0 else None
    # end of the run: highest among the buses that rose; if none did, the highest of all
    rose = end - pre > V_RISE_PU
    pool = np.where(rose, end, -np.inf) if rose.any() else end
    k = int(pool.argmax())
    m.v_end_max_pu, m.v_end_max_bus = float(end[k]), int(ids[k])
    m.v_end_rise_pu = float(end[k] - pre[k])
    pk = ("flag" if m.v_peak_pu >= criteria.v_peak_flag_pu else
          "watch" if m.v_peak_pu >= criteria.v_peak_watch_pu else "ok")
    en = "ok"
    if rose.any():
        en = ("flag" if m.v_end_max_pu >= criteria.v_end_flag_pu else
              "watch" if m.v_end_max_pu >= criteria.v_end_watch_pu else "ok")
    if pk != "ok":
        lim = criteria.v_peak_flag_pu if pk == "flag" else criteria.v_peak_watch_pu
        m.reasons.append(f"High voltage after the event: bus {m.v_peak_bus} peaks at {m.v_peak_pu:.3f} pu, "
                         f"{m.t_v_peak_s:.2f} s after the event (at or above {lim:.2f} pu; "
                         f"{m.v_peak_rise_pu:+.3f} pu from its pre-event voltage)")
    if en != "ok":
        lim = criteria.v_end_flag_pu if en == "flag" else criteria.v_end_watch_pu
        m.reasons.append(f"High voltage at the end of the run: bus {m.v_end_max_bus} is at "
                         f"{m.v_end_max_pu:.3f} pu (at or above {lim:.2f} pu; {m.v_end_rise_pu:+.3f} pu "
                         "from its pre-event voltage)")
    m.voltage_status = worst(pk, en)


def battery_summary(run, model) -> dict | None:
    """Battery power and energy: FFR plus storage, and the optional hold-time check.

    Signs: + discharge, - charge. Hold time = energy (or room) available before
    the event / end-of-run power; losses are ignored."""
    from .simulate import cumulative_mwh
    p = run.p_battery_mw
    if p is None or run.t is None:
        return None
    k = int(np.argmax(np.abs(p)))
    end = float(p[-1])
    e = float(cumulative_mwh(run.t, p)[-1])
    def at(x, i):
        return 0.0 if x is None else round(float(x[i]), 1)
    out = {"peak_mw": round(float(p[k]), 1), "peak_ffr_mw": at(run.p_ffr_mw, k),
           "peak_storage_mw": at(run.p_storage_mw, k), "end_mw": round(end, 1),
           "energy_run_mwh": round(e, 3), "mwh_per_min": round(abs(end) / 60.0, 3)}
    if model.battery_mwh > 0:
        empty = run.info.get("battery_empty_s")
        # after a run-out the end power is zero: hold the peak power instead
        hold = abs(float(p[k])) if empty is not None else abs(end)
        charging = (float(p[k]) if empty is not None else end) < 0 if hold > 0 else \
            not run.scenario.event.under_frequency
        avail = model.battery_available_mwh(charging)
        need = hold * model.battery_hold_min / 60.0
        can = avail / hold * 60.0 if hold > 0.05 else (0.0 if empty is not None else None)
        st = "flag" if empty is not None else ("ok" if can is None or need <= avail + 1e-9 else "watch")
        out.update({"mwh": model.battery_mwh, "soc_pct": model.battery_soc_pct,
                    "hold_min": model.battery_hold_min, "hold_mw": round(hold, 1),
                    "charging": bool(charging), "available_mwh": round(avail, 3),
                    "needed_mwh": round(need, 3),
                    "can_hold_min": None if can is None else round(can, 2),
                    "empty_s": None if empty is None else round(empty, 2), "status": st})
    return out


def _battery(run, model, m) -> None:
    b = battery_summary(run, model)
    if not b or "status" not in b:
        return
    m.battery_status = b["status"]
    word = "room" if b["charging"] else "energy"
    if b["empty_s"] is not None and b["available_mwh"] < 1e-3:
        m.reasons.append(f"The battery is {'full, so it cannot charge' if b['charging'] else 'empty, so it cannot discharge'}: "
                         "it gives no support in this event")
    elif b["empty_s"] is not None:
        m.reasons.append(f"The battery runs out of {word} {b['empty_s']:.2f} s after the event "
                         f"({b['available_mwh']:.3g} MWh available) and is switched off from then on")
    elif b["status"] == "watch":
        m.reasons.append(f"The battery can hold {b['hold_mw']:,.0f} MW for {b['can_hold_min']:.1f} min "
                         f"with the {word} it has ({b['available_mwh']:,.1f} MWh), less than the "
                         f"{b['hold_min']:g} min asked for ({b['needed_mwh']:,.1f} MWh)")


def evaluate(run, criteria: Criteria, t_event: float, model=None) -> Metrics:
    """Metrics and result. `model` (ModelSettings) adds the battery hold-time check."""
    if run.status == "sync_loss":
        return Metrics(status="flag", freq_status="flag", margin_status="flag",
                       reasons=["Loss of synchronism: a synchronous machine pulled out of step "
                                f"({run.message}; more than 180 degrees means it slipped poles). "
                                "Frequency values are not meaningful; a detailed stability study "
                                "is needed."])
    if not run.ok or run.f_hz is None:
        return Metrics(status="not_solved", freq_status="not_solved",
                       reasons=[f"Simulation {run.status.replace('_', ' ')}: {run.message}"])
    t, f, f0 = run.t, run.f_hz, criteria.f_nominal_hz
    post = t >= t_event
    tp, fp = t[post], f[post]
    under = run.scenario.event.under_frequency
    k = int(np.argmin(fp) if under else np.argmax(fp))
    m = Metrics(status="ok", reasons=[], extreme_hz=float(fp[k]),
                t_extreme_s=float(tp[k] - t_event))
    m.rocof_hz_s = max_window_rocof(t, f, t_event, criteria.rocof_window_s)
    m.rocof_initial_hz_s = initial_rocof(t, f, t_event)
    m.rocof_hand_hz_s = hand_rocof(run.dp_step_mw, run.ek_mws, f0)
    last = t >= t[-1] - SETTLE_AVG_S
    m.settle_hz = float(f[last].mean())
    f5 = float(np.interp(t[-1] - SETTLE_CHECK_S, t, f))
    m.settled = bool(abs(f[-1] - f5) <= SETTLE_TOL_HZ)

    if under:
        m.margin_hz = m.extreme_hz - criteria.ufls_first_step_hz
        what = f"nadir {m.extreme_hz:.3f} Hz vs first UFLS step {criteria.ufls_first_step_hz:.2f} Hz"
    else:
        m.margin_hz = criteria.overfreq_limit_hz - m.extreme_hz
        what = f"zenith {m.extreme_hz:.3f} Hz vs over-frequency limit {criteria.overfreq_limit_hz:.2f} Hz"
    if m.margin_hz < 0:
        m.margin_status = "flag"
        m.reasons.append(f"Threshold crossed: {what}")
    elif m.margin_hz < criteria.margin_watch_hz:
        m.margin_status = "watch"
        m.reasons.append(f"Margin {m.margin_hz:.3f} Hz is under the {criteria.margin_watch_hz:.2f} Hz "
                         f"watch band ({what})")
    else:
        m.margin_status = "ok"

    r = m.rocof_hz_s or 0.0
    if r >= criteria.rocof_flag_hz_s:
        m.rocof_status = "flag"
        m.reasons.append(f"RoCoF {r:.2f} Hz/s at or above {criteria.rocof_flag_hz_s:.2f} Hz/s")
    elif r >= criteria.rocof_watch_hz_s:
        m.rocof_status = "watch"
        m.reasons.append(f"RoCoF {r:.2f} Hz/s at or above {criteria.rocof_watch_hz_s:.2f} Hz/s")
    else:
        m.rocof_status = "ok"

    m.status = worst(m.margin_status, m.rocof_status)
    if not m.settled:
        m.reasons.append("Frequency still moving at the end of the run (more than 0.01 Hz "
                         "change over the last 5 s); the settling value is approximate")
    if run.v_min_pu is not None:
        m.v_end_min_pu = float(run.v_min_pu[-1])
        m.v_end_min_bus = int(run.v_min_bus[-1])
        if m.v_end_min_pu < LOW_V_PU:
            m.status = worst(m.status, "watch")
            m.reasons.append(f"Voltage at bus {m.v_end_min_bus} is {m.v_end_min_pu:.3f} pu at the end "
                             f"of the run (below {LOW_V_PU:.2f} pu); depressed voltage affects the "
                             "load and the frequency result")
    m.freq_status = m.status
    if getattr(run, "v_bus_pu", None) is not None:
        _voltage(run, criteria, t_event, m)
    if getattr(run, "f_bus_hz", None) is not None:
        rb = bus_rocof(t, run.f_bus_hz, t_event, criteria.rocof_window_s)
        if rb is not None:
            j = int(rb.argmax())
            m.rocof_local_hz_s, m.rocof_local_bus = float(rb[j]), int(run.bus_ids[j])
    if model is not None:
        _battery(run, model, m)
    m.status = worst(m.freq_status, m.voltage_status, m.battery_status)
    if not m.reasons:
        m.reasons.append("Within all screening thresholds")
    return m
