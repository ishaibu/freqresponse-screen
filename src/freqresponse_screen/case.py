"""Build the IEEE 39-bus case in ANDES for one frequency-response scenario.

The case is edited as tables (one pandas DataFrame per ANDES model) and then
loaded into ANDES. Replacing a unit removes the machine and every control
attached to it (governor, exciter, stabilizer), the same approach as
IBR-FaultScreen.
"""

from __future__ import annotations

import functools
import os
import tempfile

import andes
import pandas as pd

from .scenario import UNIT_BUSES, Event, Scenario
from .settings import SYNC_MODEL, ModelSettings

CASE_FILE = "ieee39/ieee39_full.xlsx"
#: REGCA1 + REECA1 + REPCA1 parameters are copied from this ANDES example case.
IBR_TEMPLATE_CASE = "ieee14/ieee14_solar.xlsx"
DROOP_KPG = 0.5
DROOP_KIG = 1.5
EVENT_SHEETS = ("Toggler", "Toggle", "Alter", "Fault")
SLACK_BUS = 39
BASE_MVA = 100.0

#: Changes to the ANDES example IBR parameters, applied to every IBR.
#: Frequency-control fields are set separately from the model settings.
IBR_OVERRIDES = {
    # Plant voltage control: WECC MVWG Solar PV Plant Modeling and Validation
    # Guideline (Dec 2019), example model invocation (illustrative values).
    "REPCA1": {"Kp": 18.0, "Ki": 5.0, "Tfltr": 0.02, "Tfv": 0.05, "Tft": 0.0,
               "Vfrz": 0.0, "Kc": 0.02, "emax": 0.5, "emin": -0.5,
               "dbd1": 0.0, "dbd2": 0.0, "Qmax": 0.575, "Qmin": -0.575,
               # frequency path: no extra limit on the droop term
               "femax": 99.0, "femin": -99.0},
}


@functools.lru_cache(maxsize=1)
def _read_case() -> dict:
    sheets = pd.read_excel(andes.get_case(CASE_FILE), sheet_name=None)
    return {k: v for k, v in sheets.items() if k != "Summary" and not k.startswith("_")}


def read_case() -> dict[str, pd.DataFrame]:
    """The IEEE 39-bus tables as shipped with ANDES (a fresh, editable copy)."""
    return {k: v.copy() for k, v in _read_case().items()}


@functools.lru_cache(maxsize=1)
def _ibr_template() -> dict:
    t = pd.read_excel(andes.get_case(IBR_TEMPLATE_CASE), sheet_name=None)
    rows = {k: t[k].drop(columns="uid", errors="ignore").iloc[0].to_dict()
            for k in ("REGCA1", "REECA1", "REPCA1")}
    for model, vals in IBR_OVERRIDES.items():
        rows[model].update(vals)
    return rows


def remove_events(sheets) -> list[str]:
    """Drop every event already in the case (the shipped case trips generator 1
    at 12 s); a scenario holds only the event it defines."""
    removed = []
    for name in EVENT_SHEETS:
        df = sheets.pop(name, None)
        if df is not None and not df.empty:
            removed += df["idx"].astype(str).tolist()
    return removed


def unit_row(sheets, bus: int) -> pd.Series:
    df = sheets[SYNC_MODEL]
    hit = df[df["bus"].astype(int) == int(bus)]
    if hit.empty:
        raise ValueError(f"no synchronous machine at bus {bus}")
    return hit.iloc[0]


def unit_dispatch_mw(sheets, bus: int) -> float:
    """Active power of the generator at `bus` from the case data (PV p0), MW."""
    pv = sheets["PV"]
    hit = pv[pv["bus"].astype(int) == int(bus)]
    if hit.empty:
        raise ValueError(f"bus {bus} has no PV generator")
    return float(hit.iloc[0]["p0"]) * BASE_MVA


def fleet_average_h(sheets, exclude_bus: int = SLACK_BUS) -> float:
    """MVA-weighted average inertia constant H (s, machine base) of the units
    other than `exclude_bus`. H = M / 2 (ANDES stores M = 2H on machine base)."""
    df = sheets[SYNC_MODEL]
    df = df[df["bus"].astype(int) != exclude_bus]
    sn = df["Sn"].astype(float)
    h = df["M"].astype(float) / 2.0
    return float((h * sn).sum() / sn.sum())


def set_h39(sheets, mode: str) -> float:
    """Apply the generator 39 inertia mode. Returns H (s, machine base) used."""
    df = sheets[SYNC_MODEL]
    sel = df["bus"].astype(int) == SLACK_BUS
    if mode == "as_published":
        return float(df.loc[sel, "M"].iloc[0]) / 2.0
    h = fleet_average_h(sheets)
    df.loc[sel, "M"] = 2.0 * h
    return h


def add_governor_deadband(sheets, deadband_hz: float, f0: float = 60.0) -> int:
    """Switch the TGOV1N governors to TGOV1NDB with a symmetric deadband.

    Same parameters; dbL/dbU are in per unit of speed. Returns the number of
    governors changed."""
    if deadband_hz <= 0 or "TGOV1N" not in sheets:
        return 0
    gov = sheets.pop("TGOV1N").copy()
    db = deadband_hz / f0
    gov["dbL"] = -db
    gov["dbU"] = db
    sheets["TGOV1NDB"] = gov
    return len(gov)


def _drop_linked(sheets, column, ids):
    dropped, ids = [], {str(i) for i in ids}
    for name, df in list(sheets.items()):
        if column in df.columns:
            hit = df[column].astype(str).isin(ids)
            if hit.any():
                dropped += df.loc[hit, "idx"].astype(str).tolist()
                sheets[name] = df[~hit]
    return dropped


def _step_up_branch(sheets, bus):
    lines = sheets["Line"]
    at_bus = lines[(lines["bus1"] == bus) | (lines["bus2"] == bus)]
    if at_bus.empty:
        raise ValueError(f"bus {bus} has no branch for plant control")
    xf = at_bus[at_bus["trans"] == 1] if "trans" in at_bus.columns else at_bus.iloc[0:0]
    return (xf if len(xf) == 1 else at_bus).iloc[0]["idx"]


def _busfreq_at(sheets, bus):
    bf = sheets.get("BusFreq")
    if bf is None:
        return None
    hit = bf[bf["bus"].astype(int) == int(bus)]
    return None if hit.empty else hit.iloc[0]["idx"]


def ibr_tag(bus: int) -> str:
    return f"IBR_{int(bus)}"


def replace_with_ibr(sheets, bus: int, model: ModelSettings, f0: float = 60.0) -> dict:
    """Replace the synchronous unit at `bus` with an IBR (REGCA1 + REECA1 + REPCA1).

    The IBR keeps the unit's MVA rating and active-power dispatch. In droop mode
    its output limit (PMAX, per unit of its rating) is set so it has
    `ibr_headroom` of its rating available above the dispatch.
    """
    bus = int(bus)
    if bus not in UNIT_BUSES:
        raise ValueError(f"bus {bus} is not a replaceable unit")
    m = unit_row(sheets, bus)
    syn, sn, gen = str(m["idx"]), float(m["Sn"]), m["gen"]
    p_pu_own = unit_dispatch_mw(sheets, bus) / sn
    branch = _step_up_branch(sheets, bus)

    sheets[SYNC_MODEL] = sheets[SYNC_MODEL][sheets[SYNC_MODEL]["idx"].astype(str) != syn]
    controls = _drop_linked(sheets, "syn", [syn])
    controls += _drop_linked(sheets, "avr", controls)

    tag, t = ibr_tag(bus), _ibr_template()
    droop = model.ibr_support == "droop"
    pmax = min(1.0, p_pu_own + model.ibr_headroom) if droop else 1.0
    kdroop = 100.0 / model.ibr_droop_pct * sn / BASE_MVA
    rows = {
        "REGCA1": {**t["REGCA1"], "idx": f"REG_{tag}", "name": f"REG_{tag}",
                   "bus": bus, "gen": gen, "Sn": sn, "Iolim": -1.0},
        "REECA1": {**t["REECA1"], "idx": f"REE_{tag}", "name": f"REE_{tag}",
                   "reg": f"REG_{tag}", "Imax": 1.0, "PMIN": 0.0, "PMAX": pmax,
                   **{f"I{c}{k}": 1.0 for c in "qp" for k in "1234"}},
        "REPCA1": {**t["REPCA1"], "idx": f"REP_{tag}", "name": f"REP_{tag}",
                   "ree": f"REE_{tag}", "line": branch, "busr": bus,
                   "Fflag": 1 if droop else 0,
                   # Plant power loop closed on the measured branch power so the
                   # droop settles (PLflag = 1). Gains are generic: closed-loop
                   # time constant (1 + Kpg) / Kig = 1 s.
                   "PLflag": 1 if droop else 0, "Kpg": DROOP_KPG, "Kig": DROOP_KIG,
                   # ANDES applies Ddn/Dup on the system base (found in testing:
                   # the response was Sn/100 times too small on the IBR's own
                   # base), so the per-unit droop gain is scaled by Sn / 100 MVA.
                   "Ddn": kdroop, "Dup": kdroop,
                   "fdbd1": -model.ibr_deadband_hz / f0, "fdbd2": model.ibr_deadband_hz / f0},
    }
    bf = _busfreq_at(sheets, bus)
    if bf is not None:
        rows["REPCA1"]["busf"] = bf
    for name, row in rows.items():
        new = pd.DataFrame([row])
        sheets[name] = new if name not in sheets else pd.concat([sheets[name], new],
                                                                ignore_index=True)
    return {"bus": bus, "mva": sn, "mw": p_pu_own * sn, "pmax_pu": pmax,
            "removed": [syn] + controls}


def bus_vn(sheets, bus: int) -> float:
    b = sheets["Bus"]
    hit = b[b["idx"].astype(int) == int(bus)]
    if hit.empty:
        raise ValueError(f"bus {bus} does not exist")
    return float(hit.iloc[0]["Vn"])


EVENT_LOAD = "EVENT_LOAD"


def add_event_load(sheets, event: Event) -> None:
    """Sized events: an extra PQ load at the event bus (unity power factor).

    gen_loss: the load starts out of service and is switched on at the event.
    load_trip: the load is served in the pre-event power flow (the slack,
    generator 39, supplies it) and is switched off at the event."""
    if event.kind == "gen_trip":
        return
    row = {"idx": EVENT_LOAD, "u": 1 if event.kind == "load_trip" else 0,
           "name": EVENT_LOAD, "bus": int(event.bus), "Vn": bus_vn(sheets, event.bus),
           "p0": float(event.mw) / BASE_MVA, "q0": 0.0}
    sheets["PQ"] = pd.concat([sheets["PQ"], pd.DataFrame([row])], ignore_index=True)


def event_toggles(sheets, event: Event, ibr_units) -> list[tuple[str, str]]:
    """(model, device idx) pairs switched at the event time."""
    if event.kind != "gen_trip":
        return [("PQ", EVENT_LOAD)]
    bus = int(event.bus)
    if bus in ibr_units:
        tag = ibr_tag(bus)
        return [("REPCA1", f"REP_{tag}"), ("REECA1", f"REE_{tag}"), ("REGCA1", f"REG_{tag}")]
    syn = str(unit_row(sheets, bus)["idx"])
    pairs = [(SYNC_MODEL, syn)]
    ctrl = []
    for name, df in sheets.items():
        if "syn" in df.columns:
            for i in df.loc[df["syn"].astype(str) == syn, "idx"].astype(str):
                pairs.append((name, i))
                ctrl.append(i)
    for name, df in sheets.items():
        if "avr" in df.columns:
            for i in df.loc[df["avr"].astype(str).isin(ctrl), "idx"].astype(str):
                pairs.append((name, i))
    return pairs


def max_load_trip_mw(sheets) -> float:
    """Largest load-trip size the case can serve before the event.

    The large load is supplied by generator 39 (the slack) in the pre-event
    power flow; its governor must stay below its valve limit (VMAX, per unit of
    its rating) with 2 % margin. About 660 MW for the shipped case."""
    slack_mw = float(sheets["Slack"]["p0"].iloc[0]) * BASE_MVA
    g = unit_row(sheets, SLACK_BUS)
    gov = sheets["TGOV1N"] if "TGOV1N" in sheets else sheets["TGOV1NDB"]
    vmax = float(gov.loc[gov["syn"].astype(str) == str(g["idx"]), "VMAX"].iloc[0])
    return 0.98 * vmax * float(g["Sn"]) - slack_mw


def check_load_trip_size(sheets, mw) -> None:
    cap = max_load_trip_mw(sheets)
    if mw > cap:
        raise ValueError(f"load_trip: {mw:,.0f} MW is more than generator 39 can supply before "
                         f"the event in this case (about {cap:,.0f} MW)")


def gov_sheet(sheets) -> str:
    return "TGOV1NDB" if "TGOV1NDB" in sheets else "TGOV1N"


def apply_governor_headroom(sheets, headroom: float, event: Event) -> dict:
    """Limit every governor's valve to `headroom` (fraction of the unit rating)
    above its pre-event output: VMAX = min(published VMAX, P0/Sn + headroom).

    Generator 39's pre-event output is its slack set-point plus a load-trip
    event's MW (the power flow adds losses of a few MW, so its real headroom is
    slightly less). Returns {bus: (published VMAX, new VMAX)} in per unit."""
    if headroom < 0:
        return {}
    gs = gov_sheet(sheets)
    gov = sheets[gs].copy()
    gens = sheets[SYNC_MODEL].set_index(sheets[SYNC_MODEL]["idx"].astype(str))
    out = {}
    for i, row in gov.iterrows():
        g = gens.loc[str(row["syn"])]
        bus, sn = int(g["bus"]), float(g["Sn"])
        if bus == SLACK_BUS:
            p0 = float(sheets["Slack"]["p0"].iloc[0]) * BASE_MVA
            if event.kind == "load_trip":
                p0 += float(event.mw)
        else:
            p0 = unit_dispatch_mw(sheets, bus)
        vmax = min(float(row["VMAX"]), p0 / sn + headroom)
        out[bus] = (float(row["VMAX"]), vmax)
        gov.at[i, "VMAX"] = vmax
    sheets[gs] = gov
    return out


def total_load_mw(sheets) -> float:
    """Total pre-event load of the case (PQ loads, before any event load), MW."""
    pq = sheets["PQ"]
    pq = pq[pq["idx"].astype(str) != EVENT_LOAD]
    return float(pq["p0"].sum()) * BASE_MVA


def apply_load_damping(sheets, damping: float, toggles) -> float:
    """Represent load frequency damping as an equal damping term on the
    synchronous machines in service after the event.

    Load damping d (% load per % frequency) gives dP = d * P_load * df / f0.
    Spread over the machines in service in proportion to their rating, every
    machine gets the same per-unit damping D = d * P_load / sum(Sn); the effect
    on the system (center-of-inertia) frequency is the same. Returns the total
    damping in MW per per-unit frequency."""
    if damping <= 0:
        return 0.0
    tripped = {dev for mdl, dev, *_ in toggles if mdl == SYNC_MODEL}
    g = sheets[SYNC_MODEL].copy()
    online = ~g["idx"].astype(str).isin(tripped)
    total = damping * total_load_mw(sheets)
    d_pu = total / float(g.loc[online, "Sn"].sum())
    g["D"] = 0.0
    g.loc[online, "D"] = d_pu
    sheets[SYNC_MODEL] = g
    return total


FFR_STEPS = 5
FFR_PREFIX = "FFR_"


def ffr_toggles(sheets, model: ModelSettings, t_trigger: float, charge: bool = False) -> list:
    """Dedicated-battery FFR as five equal power steps at ffr_bus, switched on
    in a staircase from t_trigger + delay to t_trigger + delay + ramp.

    Discharge (under-frequency): PQ devices with negative active power (an
    injection) totalling ffr_mw. Charge (over-frequency, two-way FFR): PQ
    devices with positive active power (a load) totalling ffr_charge_mw."""
    vn = bus_vn(sheets, model.ffr_bus)
    mw = float(model.ffr_charge_mw) if charge else -float(model.ffr_mw)
    rows, toggles = [], []
    for k in range(FFR_STEPS):
        idx = f"{FFR_PREFIX}{k + 1}"
        rows.append({"idx": idx, "u": 0, "name": idx, "bus": int(model.ffr_bus), "Vn": vn,
                     "p0": mw / FFR_STEPS / BASE_MVA, "q0": 0.0})
        t = t_trigger + model.ffr_delay_s + model.ffr_ramp_s * (k + 1) / FFR_STEPS
        toggles.append(("PQ", idx, t))
    sheets["PQ"] = pd.concat([sheets["PQ"], pd.DataFrame(rows)], ignore_index=True)
    return toggles


#: Storage plant names. The plant sits on its own bus (STORAGE_BUS_OFFSET +
#: the network bus) behind a step-up transformer.
STORAGE_TAG = "STORAGE"
STORAGE_BUS_OFFSET = 9000
#: Step-up transformer reactance on the storage plant's own rating (per unit).
STORAGE_XF_X = 0.15
#: Plant reactive-power control gains for the storage plant (Q control). The
#: voltage-control example gains (Kp 18, Ki 5) caused a small sustained
#: oscillation (about 2 mHz, 0.3 s period) in Q-control mode in testing at high
#: IBR shares; these generic gains do not.
STORAGE_Q_KP = 1.0
STORAGE_Q_KI = 1.0


@functools.cache
def base_bus_voltage(bus: int) -> float:
    """Voltage (pu) at `bus` in the shipped case's power flow."""
    ss = andes.load(andes.get_case(CASE_FILE), no_output=True, default_config=True)
    ss.PFlow.run()
    return float(ss.Bus.v.v[list(ss.Bus.idx.v).index(int(bus))])


def _append(sheets, name, row):
    new = pd.DataFrame([row])
    sheets[name] = new if name not in sheets else pd.concat([sheets[name], new], ignore_index=True)


def add_storage(sheets, model: ModelSettings, f0: float = 60.0) -> dict:
    """Battery storage in droop mode: a REGCA1 + REECA1 + REPCA1 plant with
    zero pre-event output, on its own bus connected to storage_bus by a
    step-up transformer.

    The droop gain is on the plant rating (the larger of the discharge and
    charge limits); output is limited to [-charge, +discharge] by the REECA1
    power limits. REECA1 cannot charge in ANDES 2.0.0 (its active-current
    lower limit is fixed at zero), so simulate.py sets that limit to -Imax for
    this plant after initialization. Reactive power: the plant's terminal
    voltage in the power flow is the shipped case's voltage at storage_bus,
    so it exchanges little reactive power before the event, and its plant
    controller then holds that reactive power constant (no voltage control),
    so the plant adds only its active-power droop. Its state of charge is
    not modeled (assumed sufficient for the simulated time)."""
    bus = int(model.storage_bus)
    vn = bus_vn(sheets, bus)
    mw, cmw = float(model.storage_mw), float(model.storage_cmw)
    sn = max(mw, cmw)
    nb = STORAGE_BUS_OFFSET + bus
    v0 = base_bus_voltage(bus)
    tag, t = STORAGE_TAG, _ibr_template()
    brow = sheets["Bus"].iloc[0].drop(labels=["uid"], errors="ignore").to_dict()
    brow.update({"idx": nb, "name": f"{tag}_{bus}", "Vn": vn, "v0": v0, "a0": 0.0})
    _append(sheets, "Bus", brow)
    lrow = sheets["Line"].iloc[0].drop(labels=["uid"], errors="ignore").to_dict()
    # On the 100 MVA system base, like the case's own step-up transformers:
    # REPCA1 computes the measured plant power from the line's r and x as
    # entered (found in testing: a line on another base scales the droop).
    lrow.update({"idx": f"{tag}_XF", "name": f"{tag}_XF", "bus1": nb, "bus2": bus,
                 "Vn1": vn, "Vn2": vn, "r": 0.0, "x": STORAGE_XF_X * BASE_MVA / sn, "b": 0.0,
                 "trans": 1, "tap": 1.0, "phi": 0.0, "Sn": BASE_MVA})
    _append(sheets, "Line", lrow)
    prow = sheets["PV"].iloc[0].drop(labels=["uid"], errors="ignore").to_dict()
    # numeric idx: the replaced units' IBR plants refer to their generators by number
    prow.update({"idx": nb, "name": f"{tag}_G", "bus": nb, "Vn": vn, "Sn": sn,
                 "p0": 0.0, "q0": 0.0, "v0": v0, "pmax": mw / BASE_MVA, "pmin": -cmw / BASE_MVA,
                 "qmax": sn / BASE_MVA, "qmin": -sn / BASE_MVA})
    _append(sheets, "PV", prow)
    k = 100.0 / model.storage_droop_pct * sn / BASE_MVA
    _append(sheets, "REGCA1", {**t["REGCA1"], "idx": f"REG_{tag}", "name": f"REG_{tag}",
                               "bus": nb, "gen": nb, "Sn": sn, "Iolim": -1.0})
    _append(sheets, "REECA1", {**t["REECA1"], "idx": f"REE_{tag}", "name": f"REE_{tag}",
                               "reg": f"REG_{tag}", "Imax": 1.0,
                               "PMIN": -cmw / sn, "PMAX": mw / sn,
                               **{f"I{c}{j}": 1.0 for c in "qp" for j in "1234"}})
    _append(sheets, "REPCA1", {**t["REPCA1"], "idx": f"REP_{tag}", "name": f"REP_{tag}",
                               "ree": f"REE_{tag}", "line": f"{tag}_XF", "busr": nb,
                               "Fflag": 1, "PLflag": 1, "Kpg": DROOP_KPG, "Kig": DROOP_KIG,
                               "Ddn": k, "Dup": k,
                               # constant reactive power (Q control, RefFlag = 0): the
                               # plant's response is its active-power droop only
                               "RefFlag": 0, "Kp": STORAGE_Q_KP, "Ki": STORAGE_Q_KI,
                               "fdbd1": -model.storage_deadband_hz / f0,
                               "fdbd2": model.storage_deadband_hz / f0})
    return {"bus": bus, "plant_bus": nb, "mw": mw, "charge_mw": cmw, "rating_mw": sn,
            "v0_pu": v0}


def load_config(model: ModelSettings) -> list[str]:
    if model.load_model == "constant_current":
        return ["PQ.p2p=0", "PQ.p2i=1", "PQ.p2z=0", "PQ.q2q=0", "PQ.q2i=0", "PQ.q2z=1"]
    return ["PQ.p2p=0", "PQ.p2i=0", "PQ.p2z=1", "PQ.q2q=0", "PQ.q2i=0", "PQ.q2z=1"]


def snap_time(t: float, times, tol: float = 0.002) -> float:
    """`t`, or the nearest of `times` when closer than `tol` seconds.

    ANDES can miss a switching action that comes within about 0.1 ms of another one,
    while actions at exactly the same time all work."""
    near = min(times, key=lambda x: abs(x - t), default=t)
    return float(near) if abs(near - t) < tol else t


def prepare_tables(scenario: Scenario, model: ModelSettings, f0: float = 60.0,
                   ffr_trigger_time: float | None = None,
                   battery_empty_time: float | None = None):
    """All table edits for a scenario. Returns (sheets, info).

    ffr_trigger_time: when the FFR trigger frequency is crossed (from a first
    run without FFR); None = no FFR in this run. Under-frequency events
    discharge the FFR battery; over-frequency events charge it.

    battery_empty_time: when the battery has no energy (or room) left; every
    battery device in service is switched off then. None = never in the run."""
    sheets = read_case()
    info = {"removed_events": remove_events(sheets)}
    info["h39_s"] = set_h39(sheets, model.h39_mode)
    info["h_fleet_avg_s"] = fleet_average_h(sheets)
    info["dispatch_mw"] = {b: unit_dispatch_mw(sheets, b) for b in UNIT_BUSES}
    if scenario.event.kind == "gen_trip":
        info["event_mw"] = info["dispatch_mw"][int(scenario.event.bus)]
    else:
        info["event_mw"] = float(scenario.event.mw)
    if scenario.event.kind == "load_trip":
        check_load_trip_size(sheets, scenario.event.mw)
    if model.ffr_mw > 0 or model.ffr_charge_mw > 0:
        bus_vn(sheets, model.ffr_bus)          # the FFR bus must exist
    info["governor_vmax"] = apply_governor_headroom(sheets, model.gov_headroom, scenario.event)
    info["governors_with_deadband"] = add_governor_deadband(sheets, model.gov_deadband_hz, f0)
    info["ibrs"] = [replace_with_ibr(sheets, b, model, f0) for b in scenario.ibr_units]
    info["storage"] = add_storage(sheets, model, f0) if model.storage_on else None
    add_event_load(sheets, scenario.event)
    info["toggles"] = [(m, d, model.t_event_s)
                       for m, d in event_toggles(sheets, scenario.event, scenario.ibr_units)]
    info["load_damping_mw_per_pu"] = apply_load_damping(sheets, model.load_damping, info["toggles"])
    info["load_mw"] = total_load_mw(sheets)
    if ffr_trigger_time is not None:
        info["toggles"] += ffr_toggles(sheets, model, ffr_trigger_time,
                                       charge=not scenario.event.under_frequency)
    info["ffr_trigger_time"] = ffr_trigger_time
    info["battery_empty_time"] = battery_empty_time
    if battery_empty_time is not None:
        te = snap_time(float(battery_empty_time), [t for _, _, t in info["toggles"]])
        info["toggles"] = [x for x in info["toggles"]
                           if not (str(x[1]).startswith(FFR_PREFIX) and x[2] >= te)]
        info["toggles"] += [(m, d, te) for m, d, _ in info["toggles"]
                            if str(d).startswith(FFR_PREFIX)]
        if model.storage_on:
            info["toggles"] += [("REPCA1", f"REP_{STORAGE_TAG}", te), ("REECA1", f"REE_{STORAGE_TAG}", te),
                                ("REGCA1", f"REG_{STORAGE_TAG}", te)]
    return sheets, info


def build_system(sheets, toggles, model: ModelSettings):
    """Load the tables into ANDES, add the event toggles, set up, run the power flow."""
    fd, path = tempfile.mkstemp(suffix=".xlsx")
    os.close(fd)
    try:
        with pd.ExcelWriter(path) as writer:
            for name, df in sheets.items():
                df.to_excel(writer, sheet_name=name, index=False)
        system = andes.load(path, no_output=True, default_config=True, setup=False,
                            config_option=load_config(model))
    finally:
        os.remove(path)
    for i, (mdl, dev, t) in enumerate(toggles):
        system.add("Toggle", {"idx": f"EVT_{i + 1}", "model": mdl, "dev": dev, "t": float(t)})
    system.setup()
    system.PFlow.run()
    return system
