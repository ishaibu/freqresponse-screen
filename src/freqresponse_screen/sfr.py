"""Independent recheck: a low-order system frequency response (SFR) model.

One aggregate rotating mass, every in-service governor as its own TGOV1-type
block (valve lag with limits, lead-lag, droop R, optional deadband),
and IBR droop as a first-order lag. No network, no voltage, no load damping.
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
    tripped = {dev for mdl, dev in info["toggles"] if mdl == SYNC_MODEL}
    gens = sheets[SYNC_MODEL]
    gens = gens[~gens["idx"].astype(str).isin(tripped)]
    gov_sheet = "TGOV1NDB" if "TGOV1NDB" in sheets else "TGOV1N"
    gov = sheets[gov_sheet].set_index("syn")
    p0 = {int(r["bus"]): (float(sheets["Slack"]["p0"].iloc[0]) * BASE_MVA
                          if int(r["bus"]) == 39 else unit_dispatch_mw(sheets, int(r["bus"])))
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
    ek = sum(u["h"] * u["sn"] for u in units)
    return dict(units=units, ibrs=ibrs, ek=ek, f0=f0)


def simulate(params, dp_mw, t_end=19.0):
    """Frequency (Hz) after a step `dp_mw` (positive = generation deficit) at t = 0."""
    units, ibrs, ek, f0 = params["units"], params["ibrs"], params["ek"], params["f0"]
    nu, ni = len(units), len(ibrs)
    two_h = 2.0 * ek / BASE_MVA                       # pu*s on the system base
    dp = dp_mw / BASE_MVA

    def rhs(_t, x):
        dw = x[0]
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
            dx[1 + 2 * nu + k] = (tgt - p) / b["tau"]
            pm += p / BASE_MVA
        dx[0] = (pm - dp) / two_h
        return dx

    x0 = np.zeros(1 + 2 * nu + ni)
    for j, u in enumerate(units):
        x0[1 + 2 * j] = x0[2 + 2 * j] = u["p0"]
    sol = solve_ivp(rhs, (0.0, t_end), x0, max_step=0.01, rtol=1e-7, atol=1e-9)
    return sol.t, f0 * (1.0 + sol.y[0])
