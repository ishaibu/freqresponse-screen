"""Independent recheck: a low-order system frequency response (SFR) model.

One aggregate rotating mass, every in-service governor as its own TGOV1-type
block (valve lag with limits, lead-lag, droop R, optional deadband),
IBR and storage droop as first-order lags with output limits, and the FFR
battery as the same five-step staircase in either direction. No network, no
voltage.
It is built from the case tables, not from the ANDES run; the only input taken
from the ANDES run is the size of the electrical power step the machines see
(which depends on the load model and voltage).

The model follows the classic single-machine frequency-response idea
(P. M. Anderson and M. Mirheydar, "A low-order system frequency response
model", IEEE Trans. Power Systems, 5(3), 1990), extended to one governor block
per unit. It is a check on the ANDES results, not a replacement.
"""

from __future__ import annotations

import numpy as np
from scipy.integrate import solve_ivp

from .case import BASE_MVA, DROOP_KIG, DROOP_KPG, prepare_tables, unit_dispatch_mw
from .settings import SYNC_MODEL, Settings


def _deadband(x, db):
    return np.sign(x) * max(abs(x) - db, 0.0) if db > 0 else x


def build(scenario, settings: Settings):
    """Parameters of the low-order model for a scenario (from the case tables)."""
    model, f0 = settings.model, settings.criteria.f_nominal_hz
    sheets, info = prepare_tables(scenario, model, f0)
    tripped = {dev for mdl, dev, *_ in info["toggles"] if mdl == SYNC_MODEL}
    gens = sheets[SYNC_MODEL]
    gens = gens[~gens["idx"].astype(str).isin(tripped)]
    gov_sheet = "TGOV1NDB" if "TGOV1NDB" in sheets else "TGOV1N"
    gov = sheets[gov_sheet].set_index("syn")
    slack = float(sheets["Slack"]["p0"].iloc[0]) * BASE_MVA
    if scenario.event.kind == "load_trip":
        slack += float(scenario.event.mw)
    p0 = {int(r["bus"]): (slack if int(r["bus"]) == 39 else unit_dispatch_mw(sheets, int(r["bus"])))
          for _, r in gens.iterrows()}
    units = []
    for _, g in gens.iterrows():
        gv = gov.loc[g["idx"]]
        units.append(dict(bus=int(g["bus"]), sn=float(g["Sn"]), h=float(g["M"]) / 2,
                          r=float(gv["R"]), t1=float(gv["T1"]), t2=float(gv["T2"]),
                          t3=float(gv["T3"]), vmax=float(gv["VMAX"]), vmin=float(gv["VMIN"]),
                          p0=p0[int(g["bus"])] / float(g["Sn"]),
                          db=model.gov_deadband_hz / f0))
    ibrs = []
    if model.ibr_support == "droop":
        tau = (1 + DROOP_KPG) / DROOP_KIG
        for i in info["ibrs"]:
            if scenario.event.kind == "gen_trip" and i["bus"] == scenario.event.bus:
                continue
            ibrs.append(dict(sn=i["mva"], k=100.0 / model.ibr_droop_pct, tau=tau,
                             up=(i["pmax_pu"] - i["mw"] / i["mva"]) * i["mva"],
                             dn=i["mw"], db=model.ibr_deadband_hz / f0))
    if model.storage_on:
        ibrs.append(dict(sn=model.storage_rating_mw, k=100.0 / model.storage_droop_pct,
                         tau=(1 + DROOP_KPG) / DROOP_KIG, up=model.storage_mw,
                         dn=model.storage_cmw, db=model.storage_deadband_hz / f0, battery=True))
    ek = sum(u["h"] * u["sn"] for u in units)
    ffr = None
    common = dict(delay=model.ffr_delay_s, ramp=model.ffr_ramp_s)
    if model.ffr_mw > 0 and scenario.event.under_frequency:
        ffr = dict(mw=model.ffr_mw, trigger=model.ffr_trigger_hz, above=False, **common)
    elif model.ffr_charge_mw > 0 and not scenario.event.under_frequency:
        ffr = dict(mw=-model.ffr_charge_mw, trigger=model.ffr_over_trigger_hz, above=True, **common)
    return dict(units=units, ibrs=ibrs, ek=ek, f0=f0,
                damp=info.get("load_damping_mw_per_pu", 0.0), ffr=ffr)


def simulate(params, dp_mw, t_end=19.0):
    """Frequency (Hz) after a step `dp_mw` (positive = generation deficit) at t = 0.

    With FFR, the model is solved twice like the main simulation: first without
    FFR to find its own trigger time, then with the battery's staircase
    injection (same five steps) from that time; for an over-frequency event
    the battery charges instead (two-way FFR)."""
    t, f = _simulate(params, dp_mw, t_end, None)
    ffr = params.get("ffr")
    if ffr:
        crossed = (f > ffr["trigger"]) if ffr.get("above") else (f < ffr["trigger"])
        hit = np.nonzero(crossed)[0]
        if hit.size:
            k = int(hit[0])
            tc = float(t[k - 1] + (ffr["trigger"] - f[k - 1]) * (t[k] - t[k - 1]) / (f[k] - f[k - 1]))
            t, f = _simulate(params, dp_mw, t_end, tc)
    return t, f


def _ffr_mw(ffr, t_trigger, t):
    from .case import FFR_STEPS
    if t_trigger is None:
        return 0.0
    n = 0
    for k in range(FFR_STEPS):
        if t >= t_trigger + ffr["delay"] + ffr["ramp"] * (k + 1) / FFR_STEPS:
            n += 1
    return ffr["mw"] * n / FFR_STEPS


def _simulate(params, dp_mw, t_end, t_trigger):
    units, ibrs, ek, f0 = params["units"], params["ibrs"], params["ek"], params["f0"]
    nu, ni = len(units), len(ibrs)
    two_h = 2.0 * ek / BASE_MVA                       # pu*s on the system base
    dp = dp_mw / BASE_MVA
    t_off = params.get("t_battery_off")               # battery out of energy, s after the event

    def rhs(_t, x):
        dw = x[0]
        off = t_off is not None and _t >= t_off
        dx = np.zeros_like(x)
        pm = 0.0
        for j, u in enumerate(units):
            v, xl = x[1 + 2 * j], x[2 + 2 * j]
            target = u["p0"] + (-_deadband(dw, u["db"])) / u["r"]
            dv = (target - v) / u["t1"]
            if (v >= u["vmax"] and dv > 0) or (v <= u["vmin"] and dv < 0):
                dv = 0.0
            dx[1 + 2 * j] = dv
            dx[2 + 2 * j] = (v - xl) / u["t3"]
            y = u["t2"] / u["t3"] * v + (1 - u["t2"] / u["t3"]) * xl
            pm += (y - u["p0"]) * u["sn"] / BASE_MVA
        for k, b in enumerate(ibrs):
            p = x[1 + 2 * nu + k]
            tgt = -b["k"] * _deadband(dw, b["db"]) * b["sn"]
            tgt = min(max(tgt, -b["dn"]), b["up"])
            if off and b.get("battery"):               # out of energy: no more output
                p, tgt = 0.0, 0.0
            dx[1 + 2 * nu + k] = (tgt - p) / b["tau"]
            pm += p / BASE_MVA
        pm += _ffr_mw(params.get("ffr") or {}, t_trigger, _t) / BASE_MVA if t_trigger is not None and not off else 0.0
        dx[0] = (pm - dp - params.get("damp", 0.0) / BASE_MVA * dw) / two_h
        return dx

    x0 = np.zeros(1 + 2 * nu + ni)
    for j, u in enumerate(units):
        x0[1 + 2 * j] = x0[2 + 2 * j] = u["p0"]
    sol = solve_ivp(rhs, (0.0, t_end), x0, max_step=0.01, rtol=1e-7, atol=1e-9)
    return sol.t, f0 * (1.0 + sol.y[0])
