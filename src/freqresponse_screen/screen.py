"""Run a full screening: one main event, every unit trip, and two scans
(event size x IBR share). Results are plain dicts and lists (JSON-ready)."""

from __future__ import annotations

import copy
import functools
import multiprocessing as mp
import os
import platform
from datetime import datetime, timezone

import andes
import numpy as np

from . import __version__, sfr
from .case import BASE_MVA, max_load_trip_mw, read_case, unit_dispatch_mw
from .metrics import battery_summary, bus_rocof, evaluate, time_above
from .scenario import (DEFAULT_IBR_ORDER, DEFAULT_LOAD_TRIP_BUS, DEFAULT_LOSS_BUS, UNIT_BUSES,
                       Event, Scenario, ibr_units_for_step)
from .settings import Settings
from .simulate import run

#: Default scan sizes (MW).
LOSS_SIZES = (200, 400, 600, 800, 1000, 1200, 1400)
LOAD_TRIP_SIZES = (100, 200, 300, 400, 500, 600)
THREAD_VARS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")
#: Each worker is replaced after this many simulations to release memory.
MAX_TASKS_PER_WORKER = 10
#: Trace sample spacing stored in reports (s).
TRACE_DT = 0.05


@functools.lru_cache(maxsize=1)
def base_generation() -> dict:
    """Pre-event dispatch of every unit (MW) from the shipped case's power flow."""
    sheets = read_case()
    ss = andes.load(andes.get_case("ieee39/ieee39_full.xlsx"), no_output=True,
                    default_config=True)
    ss.PFlow.run()
    slack = float(ss.Slack.p.v[0]) * BASE_MVA
    out = {b: unit_dispatch_mw(sheets, b) for b in UNIT_BUSES}
    out[39] = slack
    return out


def ibr_share_pct(units) -> float:
    gen = base_generation()
    return 100.0 * sum(gen[b] for b in units) / sum(gen.values())


def _trace(res, t_event):
    if res.t is None:
        return None
    grid = np.arange(0.0, res.t[-1] + 1e-9, TRACE_DT)
    f = np.interp(grid, res.t, res.f_hz)
    v = np.interp(grid, res.t, res.v_min_pu) if res.v_min_pu is not None else None
    # highest bus voltage at each instant, with the bus that has it. The exact peak
    # (time, value and bus) is in the metrics; the dashboard adds that point to the curve.
    vx, buses = None, {}
    if res.v_bus_pu is not None:
        vx = np.interp(grid, res.t, res.v_bus_pu.max(axis=1))
        near = np.abs(res.t[:, None] - grid[None, :]).argmin(axis=0)
        buses = {"vxb": _runs(res.bus_ids[res.v_bus_pu[near].argmax(axis=1)]),
                 "vb": _runs(res.bus_ids[res.v_bus_pu[near].argmin(axis=1)])}
    return {"t": [round(x - t_event, 3) for x in grid], "f": [round(x, 4) for x in f],
            "v": None if v is None else [round(x, 4) for x in v],
            "vx": None if vx is None else [round(float(x), 4) for x in vx], **buses}


def _runs(ids) -> list:
    """Run-length form of a bus list: [[first index, bus], ...], one entry per change."""
    return [[i, int(b)] for i, b in enumerate(ids) if i == 0 or b != ids[i - 1]]


def _buses(res, settings) -> dict | None:
    """Per-bus values for the network map: pre-event, highest and end voltage, RoCoF."""
    if not res.ok or res.v_bus_pu is None:
        return None
    t_ev = settings.model.t_event_s
    post = res.t >= t_ev
    rb = bus_rocof(res.t, res.f_bus_hz, t_ev, settings.criteria.rocof_window_s)
    def r3(a):
        return [round(float(x), 3) for x in a]
    return {"bus": [int(b) for b in res.bus_ids], "v_pre": r3(res.v_bus_pu[0]),
            "v_peak": r3(res.v_bus_pu[post].max(axis=0)), "v_end": r3(res.v_bus_pu[-1]),
            "above_s": [round(float(x), 2) for x in
                        time_above(res.t[post], res.v_bus_pu[post], settings.criteria.v_peak_watch_pu)],
            "rocof": None if rb is None else r3(rb)}


def run_record(scenario: Scenario, settings: Settings, with_sfr: bool = False,
               trace: bool = True) -> dict:
    res = run(scenario, settings)
    t_ev = settings.model.t_event_s
    m = evaluate(res, settings.criteria, t_ev, settings.model)
    ev = scenario.event
    rec = {"event": {"kind": ev.kind, "bus": ev.bus, "mw": round(res.info.get("event_mw", ev.mw), 1),
                     "label": ev.label(), "under": ev.under_frequency},
           "ibr_units": list(scenario.ibr_units), "step": len(scenario.ibr_units),
           "ibr_share_pct": round(ibr_share_pct(scenario.ibr_units), 1),
           "status_sim": res.status, "message": res.message,
           "ek_mws": round(res.ek_mws, 1),
           # unknown when the run failed at or before the event instant
           "dp_step_mw": round(res.dp_step_mw, 1) if res.status != "sim_fail" else None,
           "runtime_s": round(res.runtime_s, 2), "metrics": m.to_dict(),
           "h39_s": round(res.info.get("h39_s", float("nan")), 3)}
    mod = settings.model
    if (mod.ffr_mw > 0 and ev.under_frequency) or (mod.ffr_charge_mw > 0 and not ev.under_frequency):
        trig = res.info.get("ffr_trigger_time_s")
        rec["ffr"] = {"triggered": bool(res.info.get("ffr_triggered")),
                      "t_trigger_s": None if trig is None else round(trig, 3),
                      "mode": "discharge" if ev.under_frequency else "charge",
                      "mw": mod.ffr_mw if ev.under_frequency else mod.ffr_charge_mw}
    if res.p_storage_mw is not None and res.t is not None:
        p = res.p_storage_mw
        k = int(np.argmax(np.abs(p)))
        rec["storage"] = {"peak_mw": round(float(p[k]), 1), "end_mw": round(float(p[-1]), 1),
                          "discharge_limit_mw": mod.storage_mw, "charge_limit_mw": mod.storage_cmw}
    if res.ok:
        b = battery_summary(res, mod)
        if b:
            rec["battery"] = b
        rec["buses"] = _buses(res, settings)
    if trace:
        rec["trace"] = _trace(res, t_ev)
    if with_sfr and res.ok:
        params = sfr.build(scenario, settings)
        params["t_battery_off"] = res.info.get("battery_empty_s")
        ts, fs = sfr.simulate(params, res.dp_step_mw, settings.model.t_end_s - t_ev)
        k = int(np.argmin(fs) if ev.under_frequency else np.argmax(fs))
        grid = np.arange(0.0, ts[-1] + 1e-9, TRACE_DT)
        rec["sfr"] = {"extreme_hz": round(float(fs[k]), 4), "t_extreme_s": round(float(ts[k]), 3),
                      "end_hz": round(float(fs[-1]), 4), "ek_mws": round(params["ek"], 1),
                      "t": [round(x, 3) for x in grid],
                      "f": [round(float(x), 4) for x in np.interp(grid, ts, fs)]}
    return rec


def _worker(args):
    scenario, settings_dict, with_sfr = args
    return run_record(scenario, Settings.from_dict(settings_dict), with_sfr)


def run_many(scenarios, settings: Settings, jobs: int = 1, with_sfr=False, progress=None):
    return run_tasks([(s, settings.to_dict(), with_sfr) for s in scenarios], jobs, progress)


def run_tasks(tasks, jobs: int = 1, progress=None):
    """Run (scenario, settings dict, with_sfr) tasks, in order."""
    out = []
    if jobs <= 1:
        for i, t in enumerate(tasks):
            out.append(_worker(t))
            if progress:
                progress(i + 1, len(tasks))
        return out
    # One math-library thread per worker. Without this, every worker starts as many
    # OpenBLAS/OpenMP threads as the computer has processors, each with its own
    # memory buffers, which can exhaust memory on Windows with many workers.
    for var in THREAD_VARS:
        os.environ[var] = "1"
    jobs = min(jobs, len(tasks))
    ctx = mp.get_context("spawn")
    with ctx.Pool(jobs, maxtasksperchild=MAX_TASKS_PER_WORKER) as pool:
        for i, r in enumerate(pool.imap(_worker, tasks)):
            out.append(r)
            if progress:
                progress(i + 1, len(tasks))
    return out


def scan_scenarios(kind, bus, sizes, order=DEFAULT_IBR_ORDER):
    return [Scenario(Event(kind, bus, mw), ibr_units_for_step(k, order))
            for k in range(len(order) + 1) for mw in sizes]


#: Support options of the compare view, in display order.
COMPARE_OPTIONS = ("none", "ibr_droop", "ffr", "storage", "ffr_storage")
#: Battery size used in the comparison when the settings have none, MW.
COMPARE_MW = 200.0


def compare_settings(settings: Settings, option: str) -> tuple[Settings, str]:
    """`settings` with only the given support option on, and its label. Sizes, droop
    and triggers come from the settings; a battery that is off gets COMPARE_MW both ways."""
    if option not in COMPARE_OPTIONS:
        raise ValueError(f"compare option must be one of {COMPARE_OPTIONS}")
    s = copy.deepcopy(settings)
    m, u = s.model, settings.model
    ffr = (u.ffr_mw, u.ffr_charge_mw) if u.ffr_mw > 0 or u.ffr_charge_mw > 0 else (COMPARE_MW, COMPARE_MW)
    sto = (u.storage_mw, u.storage_cmw) if u.storage_on else (COMPARE_MW, COMPARE_MW)
    m.ibr_support = "droop" if option == "ibr_droop" else "none"
    m.ffr_mw, m.ffr_charge_mw = ffr if option in ("ffr", "ffr_storage") else (0.0, 0.0)
    m.storage_mw, m.storage_charge_mw = sto if option in ("storage", "ffr_storage") else (0.0, -1.0)
    if not m.battery_on:
        m.battery_mwh = 0.0

    def size(pair):
        return f"{pair[0]:,.0f} MW" if pair[0] == pair[1] else f"{pair[0]:,.0f}/{pair[1]:,.0f} MW"
    label = {"none": "No support", "ibr_droop": f"IBR droop {u.ibr_droop_pct:g} %",
             "ffr": f"{size(ffr)} FFR", "storage": f"{size(sto)} storage droop",
             "ffr_storage": f"{size(ffr)} FFR + {size(sto)} storage droop"}[option]
    return s.validate(), label


def default_compare(main_step: int) -> tuple:
    """IBR droop is left out when no unit is replaced (there is no IBR to respond)."""
    return ("none", "ibr_droop", "ffr", "ffr_storage") if main_step else ("none", "ffr", "storage", "ffr_storage")


def screen(settings: Settings | None = None, *, main_event: Event | None = None,
           main_step: int = 0, order=DEFAULT_IBR_ORDER, scans: bool = True,
           loss_bus=DEFAULT_LOSS_BUS, loss_sizes=LOSS_SIZES,
           trip_bus=DEFAULT_LOAD_TRIP_BUS, trip_sizes=LOAD_TRIP_SIZES,
           compare=None, jobs: int = 1, progress=None) -> dict:
    """Full screening. Returns a JSON-ready dict for reports and dashboards.

    compare: 2 to 4 of COMPARE_OPTIONS for the main event; None = the default
    four; an empty tuple = no comparison."""
    settings = (settings or Settings()).validate()
    order = tuple(int(b) for b in order)
    if sorted(order) != sorted(UNIT_BUSES):
        raise ValueError(f"IBR order must list each of {UNIT_BUSES} once")
    main_event = main_event or Event("gen_trip", 38)
    main_units = ibr_units_for_step(main_step, order)
    cap = max_load_trip_mw(read_case())
    if any(mw > cap for mw in trip_sizes):
        raise ValueError(f"load-trip scan sizes must not exceed about {cap:,.0f} MW in this case")

    compare = default_compare(main_step) if compare is None else tuple(dict.fromkeys(compare))
    if compare and not 2 <= len(compare) <= 4:
        raise ValueError("compare needs 2 to 4 different support options")
    options = [(c, *compare_settings(settings, c)) for c in compare]

    main = run_record(Scenario(main_event, main_units), settings, with_sfr=True)
    trips = [Scenario(Event("gen_trip", b), main_units) for b in UNIT_BUSES]
    scen = list(trips)
    if scans:
        scen += scan_scenarios("gen_loss", loss_bus, loss_sizes, order)
        scen += scan_scenarios("load_trip", trip_bus, trip_sizes, order)
    tasks = [(s, settings.to_dict(), False) for s in scen]
    tasks += [(Scenario(main_event, main_units), s.to_dict(), False) for _, s, _ in options]
    recs = run_tasks(tasks, jobs=jobs, progress=progress)
    unit_trips, rest, comp = recs[:len(trips)], recs[len(trips):len(scen)], recs[len(scen):]
    nl = len(loss_sizes) * (len(order) + 1)
    gen = base_generation()
    return {
        "tool": "FreqResponse-Screen", "version": __version__,
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "case": "IEEE 39-bus (ANDES ieee39_full.xlsx)",
        "andes_version": andes.__version__, "python": platform.python_version(),
        "settings": settings.to_dict(),
        "order": list(order),
        "steps": [{"step": k, "units": list(order[:k]),
                   "share_pct": round(ibr_share_pct(order[:k]), 1)} for k in range(len(order) + 1)],
        "dispatch_mw": {str(b): round(v, 1) for b, v in gen.items()},
        "main": main, "main_step": main_step,
        "unit_trips": unit_trips,
        "compare": [{"option": c, "label": lab, "record": r}
                    for (c, _, lab), r in zip(options, comp)],
        "scans": [] if not scans else [
            {"kind": "gen_loss", "bus": loss_bus, "sizes": list(loss_sizes), "cells": rest[:nl]},
            {"kind": "load_trip", "bus": trip_bus, "sizes": list(trip_sizes), "cells": rest[nl:]},
        ],
    }
