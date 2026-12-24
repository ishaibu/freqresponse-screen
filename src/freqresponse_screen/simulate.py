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

from .case import (
    BASE_MVA,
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
    inertia) frequency and acts on it."""
    settings = (settings or Settings()).validate()
    model = settings.model
    t0 = time.perf_counter()
    res = _run_retry(scenario, settings, None)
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
    res.runtime_s = time.perf_counter() - t0
    return res


def _run_retry(scenario, settings, ffr_time):
    tried = []
    for step in (settings.model.step_s,) + RETRY_STEPS_S:
        res = _run_once(scenario, settings, step, ffr_time)
        tried.append(step)
        if res.status not in ("sim_fail",):
            break
    res.info["steps_tried_s"] = tried
    if res.status == "sim_fail" and len(tried) > 1:
        res.message += f" (also tried time steps of {', '.join(f'{x * 1000:.1f}' for x in tried[1:])} ms)"
    return res


def _run_once(scenario: Scenario, settings: Settings, step_s: float,
              ffr_time: float | None = None) -> RunResult:
    model, f0 = settings.model, settings.criteria.f_nominal_hz
    sheets, info = prepare_tables(scenario, model, f0, ffr_time)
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
