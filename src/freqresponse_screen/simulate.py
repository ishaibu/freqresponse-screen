"""Run one scenario in ANDES and collect the frequency response.

Frequency is reported as the center-of-inertia (COI) frequency of the
synchronous machines in service after the event: the inertia-weighted average
rotor speed. Every run ends with a status:

==============  ==============================================================
``completed``   reached the end time
``pf_fail``     the pre-event power flow did not converge
``init_fail``   the dynamic model did not initialize
``sim_fail``    the time-domain simulation stopped numerically
``sync_loss``   a machine pulled out of step (rotor angle more than 180 degrees
                from the COI angle); frequency results are not meaningful
==============  ==============================================================
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import andes
import numpy as np

from .busfreq import divider
from .case import (
    BASE_MVA,
    FFR_PREFIX,
    FFR_STEPS,
    STORAGE_BUS_OFFSET,
    STORAGE_TAG,
    build_system,
    prepare_tables,
)
from .scenario import Scenario
from .settings import SYNC_MODEL, Settings

andes.config_logger(stream_level=50)

STATUSES = ("completed", "pf_fail", "init_fail", "sim_fail", "sync_loss")
#: End-time padding: ANDES 2.0.0 can shrink its last step to zero exactly at the
#: end time and report a failure (diagnosed in IBR-FaultScreen).
END_PAD_S = 1e-6
SYNC_LOSS_DEG = 180.0


@dataclass
class RunResult:
    scenario: Scenario
    status: str
    message: str = ""
    t: np.ndarray | None = None
    f_hz: np.ndarray | None = None           # COI frequency, Hz
    pe_sync_mw: np.ndarray | None = None     # total electrical power of online machines
    v_min_pu: np.ndarray | None = None       # lowest bus voltage at each instant
    v_min_bus: np.ndarray | None = None      # bus where that lowest voltage is
    v_bus_pu: np.ndarray | None = None       # every network bus voltage (time x bus)
    f_bus_hz: np.ndarray | None = None       # every network bus frequency (time x bus)
    bus_ids: np.ndarray | None = None        # bus numbers of those columns
    p_ffr_mw: np.ndarray | None = None       # FFR battery active power (+ discharge, - charge)
    p_ibr_mw: np.ndarray | None = None       # total IBR active power (storage excluded)
    p_storage_mw: np.ndarray | None = None   # storage active power (+ discharge, - charge)
    info: dict = field(default_factory=dict)
    #: Kinetic energy stored in the synchronous machines in service after the
    #: event, MW*s (sum of H * S).
    ek_mws: float = 0.0
    #: Electrical power step seen by the machines in service just after the event, MW.
    dp_step_mw: float = 0.0
    machines_online: list = field(default_factory=list)
    runtime_s: float = 0.0

    @property
    def ok(self) -> bool:
        return self.status == "completed"

    @property
    def p_battery_mw(self) -> np.ndarray | None:
        """FFR battery plus storage plant, MW (+ discharge, - charge)."""
        parts = [p for p in (self.p_ffr_mw, self.p_storage_mw) if p is not None]
        return sum(parts) if parts else None


def cumulative_mwh(t, p_mw) -> np.ndarray:
    """Running energy (MWh) of a power trace: trapezoidal rule, 3,600 s per hour."""
    t, p = np.asarray(t, float), np.asarray(p_mw, float)
    return np.concatenate([[0.0], np.cumsum(np.diff(t) * (p[1:] + p[:-1]) / 2.0)]) / 3600.0


def battery_empty_time(res, model) -> float | None:
    """When the battery first has no energy (or room) left; None = not in this run."""
    p = res.p_battery_mw
    if model.battery_mwh <= 0 or p is None or res.t is None:
        return None
    e = cumulative_mwh(res.t, p)
    out = []
    for used, avail in ((e, model.battery_available_mwh(False)), (-e, model.battery_available_mwh(True))):
        hit = np.nonzero(used > avail + 1e-9)[0]
        if hit.size:
            k = int(hit[0])
            f = (avail - used[k - 1]) / (used[k] - used[k - 1]) if k and used[k] > used[k - 1] else 0.0
            out.append(float(res.t[k - 1] + max(f, 0.0) * (res.t[k] - res.t[k - 1])) if k else float(res.t[0]))
    return max(min(out), model.t_event_s) if out else None


def _series(system, var):
    arr = system.dae.ts.x if var.v_code == "x" else system.dae.ts.y
    return np.asarray(arr[:, var.a], dtype=float)


#: Finer steps tried when a run fails numerically (IBR-FaultScreen found that a
#: finer step often resolves ANDES convergence failures at a switching instant).
RETRY_STEPS_S = (1 / 120, 1 / 480)


def run(scenario: Scenario, settings: Settings | None = None) -> RunResult:
    """Simulate one scenario; on a numerical failure, retry with finer steps.

    With FFR on, an event is simulated twice: first without FFR to find when
    the frequency first falls below the FFR trigger (under-frequency events,
    the battery discharges) or rises above the over-frequency trigger
    (over-frequency events, the battery charges: two-way FFR), then with the
    battery switched from that time. Up to the trigger both runs are
    identical, so this equals a battery that measures the (center-of-
    inertia) frequency and acts on it.

    With a battery energy set, a run in which the battery would use up its
    energy (or its room to charge) is repeated with the battery switched off
    from that moment."""
    settings = (settings or Settings()).validate()
    model = settings.model
    t0 = time.perf_counter()
    res = _run_retry(scenario, settings, None)
    tc = None
    under = scenario.event.under_frequency
    armed = model.ffr_mw > 0 if under else model.ffr_charge_mw > 0
    if armed and res.ok:
        t, f = res.t, res.f_hz
        trig = model.ffr_trigger_hz if under else model.ffr_over_trigger_hz
        crossed = (f < trig) if under else (f > trig)
        hit = np.nonzero((t > model.t_event_s) & crossed)[0]
        if hit.size:
            k = int(hit[0])
            # interpolate the crossing between the last sample before and this one
            t1, t2, f1, f2 = t[k - 1], t[k], f[k - 1], f[k]
            tc = float(t1 + (trig - f1) * (t2 - t1) / (f2 - f1)) if f1 != f2 else float(t2)
            res2 = _run_retry(scenario, settings, tc)
            res2.info["ffr_triggered"] = True
            res2.info["ffr_trigger_time_s"] = tc - model.t_event_s
            res = res2
        else:
            res.info["ffr_triggered"] = False
    te = battery_empty_time(res, model) if res.ok else None
    if te is not None:
        keep = {k: v for k, v in res.info.items() if k in ("ffr_triggered", "ffr_trigger_time_s")}
        res = _run_retry(scenario, settings, tc, te)
        res.info.update(keep)
        res.info["battery_empty_s"] = te - model.t_event_s
        # (its output fades within about 0.4 s, through the lag of its controls)
        if res.ok and np.any(np.abs(res.p_battery_mw[res.t > te + 1.0]) > 0.5):
            res.status = "not_converged"                 # never report a battery that kept running
            res.message = "the battery could not be switched off when it ran out of energy"
    res.runtime_s = time.perf_counter() - t0
    return res


def _run_retry(scenario, settings, ffr_time, empty_time=None):
    tried = []
    for step in (settings.model.step_s,) + RETRY_STEPS_S:
        res = _run_once(scenario, settings, step, ffr_time, empty_time)
        tried.append(step)
        if res.status not in ("sim_fail",):
            break
    res.info["steps_tried_s"] = tried
    if res.status == "sim_fail" and len(tried) > 1:
        res.message += f" (also tried time steps of {', '.join(f'{x * 1000:.1f}' for x in tried[1:])} ms)"
    return res


def _ffr_power(t, v, toggles, model, under) -> np.ndarray:
    """FFR battery power (MW, + discharge): the steps in service, scaled with the
    bus voltage like the load model they use (constant current: V / V0)."""
    steps = np.zeros_like(t)
    state = {}
    for _, dev, tt in sorted((x for x in toggles if str(x[1]).startswith(FFR_PREFIX)), key=lambda x: x[2]):
        state[dev] = not state.get(dev, False)
        steps += np.where(t > tt + 1e-9, 1.0 if state[dev] else -1.0, 0.0)
    ratio = v / v[0]
    if model.load_model == "constant_impedance":
        ratio = ratio ** 2
    return (model.ffr_mw if under else -model.ffr_charge_mw) * steps / FFR_STEPS * ratio


def _run_once(scenario: Scenario, settings: Settings, step_s: float,
              ffr_time: float | None = None, empty_time: float | None = None) -> RunResult:
    model, f0 = settings.model, settings.criteria.f_nominal_hz
    sheets, info = prepare_tables(scenario, model, f0, ffr_time, empty_time)
    res = RunResult(scenario=scenario, status="completed", info=info)
    try:
        system = build_system(sheets, info["toggles"], model)
    except Exception as err:                                   # bad case edits
        res.status, res.message = "init_fail", f"{type(err).__name__}: {err}"
        return res
    if not system.PFlow.converged:
        res.status, res.message = "pf_fail", "pre-event power flow did not converge"
        return res
    cfg = system.TDS.config
    cfg.tf = model.t_end_s + END_PAD_S
    cfg.tstep = step_s
    cfg.no_tqdm = 1
    cfg.criteria = 0      # own check below (ANDES's would include the tripped unit)
    try:
        if info.get("storage"):
            # REECA1's lower active-current limit is a constant 0 in ANDES 2.0.0,
            # so a REECA1 plant cannot charge. For the storage plant only, set it
            # to -Imax after initialization (it is not recomputed afterwards).
            system.TDS.init()
            ree = system.REECA1
            i = list(ree.idx.v).index(f"REE_{STORAGE_TAG}")
            ree.Ipmin.v[i] = -ree.Imax.v[i]
        system.TDS.run()
    except Exception as err:
        res.status, res.message = "sim_fail", f"{type(err).__name__}: {err}"
        return res
    if getattr(system.TDS, "test_ok", None) is False:
        res.status, res.message = "init_fail", "dynamic initialization failed"
        return res

    g = getattr(system, SYNC_MODEL)
    t = np.asarray(system.dae.ts.t, dtype=float)
    omega, delta = _series(system, g.omega), _series(system, g.delta)
    pe = _series(system, g.Pe) * BASE_MVA
    m_sys = np.asarray(g.M.v, dtype=float)              # 2H on the system base
    tripped = {dev for mdl, dev, *_ in info["toggles"] if mdl == SYNC_MODEL}
    online = np.array([str(i) not in tripped for i in g.idx.v])
    w = m_sys * online
    f = f0 * (omega * w).sum(axis=1) / w.sum()
    res.t, res.f_hz = t, f
    v = _series(system, system.Bus.v)
    bus_ids = np.asarray(system.Bus.idx.v)
    net = np.array([int(b) < STORAGE_BUS_OFFSET for b in bus_ids])   # skip the storage plant's own bus
    v, bus_ids = v[:, net], bus_ids[net]
    k = v.argmin(axis=1)
    res.v_min_pu = v[np.arange(v.shape[0]), k]
    res.v_min_bus = bus_ids[k]
    res.v_bus_pu, res.bus_ids = v, bus_ids.astype(int)
    if online.any():
        dmat = divider(sheets, [int(b) for b, on in zip(g.bus.v, online) if on], res.bus_ids)
        res.f_bus_hz = f0 * (1.0 + (omega[:, online] - 1.0) @ dmat.T)
    if ffr_time is not None:
        res.p_ffr_mw = _ffr_power(t, v[:, list(res.bus_ids).index(int(model.ffr_bus))], info["toggles"],
                                  model, scenario.event.under_frequency)
    res.pe_sync_mw = (pe * online).sum(axis=1)
    res.machines_online = [int(b) for b, on in zip(g.bus.v, online) if on]
    res.ek_mws = float((m_sys * online).sum() / 2.0 * BASE_MVA)
    if getattr(system, "REGCA1", None) is not None and system.REGCA1.n:
        reg = system.REGCA1
        p = _series(system, reg.Pe) * BASE_MVA
        is_st = np.array([str(i) == f"REG_{STORAGE_TAG}" for i in reg.idx.v])
        res.p_ibr_mw = p[:, ~is_st].sum(axis=1) if (~is_st).any() else None
        res.p_storage_mw = p[:, is_st].sum(axis=1) if is_st.any() else None

    i0 = int(np.searchsorted(t, model.t_event_s - 1e-9))     # first sample at/after event
    before = max(i0 - 1, 0)
    after = int(np.searchsorted(t, model.t_event_s + 1e-9))   # first sample after event
    if after < t.size:
        res.dp_step_mw = float(res.pe_sync_mw[after] - res.pe_sync_mw[before])

    reached = float(t[-1])
    if reached < model.t_end_s - 1e-3:
        res.status = "sim_fail"
        res.message = (system.TDS.err_msg or "") or f"simulation stopped at t = {reached:.3f} s"
    coi_angle = (delta * w).sum(axis=1) / w.sum()
    dev = np.abs(delta - coi_angle[:, None]) * online
    spread = float(dev.max()) if online.any() else 0.0
    if np.degrees(spread) > SYNC_LOSS_DEG:
        worst_bus = int(np.asarray(g.bus.v)[int(dev.max(axis=0).argmax())])
        res.status = "sync_loss"
        res.message = (f"generator at bus {worst_bus}: rotor angle reached "
                       f"{np.degrees(spread):.0f} degrees from the COI angle")
    return res
