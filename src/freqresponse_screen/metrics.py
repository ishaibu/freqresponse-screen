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


def evaluate(run, criteria: Criteria, t_event: float) -> Metrics:
    if run.status == "sync_loss":
        return Metrics(status="flag", margin_status="flag",
                       reasons=["Loss of synchronism: a synchronous machine pulled out of step "
                                f"({run.message}; more than 180 degrees means it slipped poles). "
                                "Frequency values are not meaningful; a detailed stability study "
                                "is needed."])
    if not run.ok or run.f_hz is None:
        return Metrics(status="not_solved",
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
    if not m.reasons:
        m.reasons.append("Within all screening thresholds")
    return m
