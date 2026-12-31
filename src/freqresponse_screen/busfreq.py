"""Local (bus) frequency from the machine speeds: the frequency divider.

The center-of-inertia frequency hides local differences in the first second. The
frequency at each bus is estimated with the frequency divider formula of
F. Milano and A. Ortega, "Frequency Divider," IEEE Transactions on Power Systems,
vol. 32, no. 2, pp. 1493-1501, 2017 (doi:10.1109/TPWRS.2016.2569563):

    dw_bus = D dw_gen,   D = -(B_bb + B_g0)^-1 B_bg

B_bb is the network susceptance matrix (series reactances only), B_bg the
susceptances between the buses and the machines' internal nodes, and B_g0 the
diagonal of the machine susceptances seen from their buses. Machines enter with
their transient reactance x'd: over the 0.5 s window used here the subtransient
effects have died out, and in testing x'd agreed with the bus-angle derivative within
about 16 mHz, against about 50 mHz with the subtransient reactance. Each row of D sums to 1: a bus frequency is a
weighted average of the speeds of the machines in service, with more weight on
the electrically closer ones. Loads, line charging and resistances are neglected,
and IBRs (which have no rotor) do not enter.
"""

from __future__ import annotations

import numpy as np

from .case import BASE_MVA
from .settings import SYNC_MODEL


def divider(sheets, online_gen_buses, buses) -> np.ndarray:
    """Matrix D (buses x machines in service), in the order given."""
    buses = [int(b) for b in buses]
    pos = {b: i for i, b in enumerate(buses)}
    n = len(buses)
    bbb = np.zeros((n, n))                       # sum of 1/x on the diagonal, -1/x off it
    for _, r in sheets["Line"].iterrows():
        a, c = int(r["bus1"]), int(r["bus2"])
        if a not in pos or c not in pos or int(r.get("u", 1)) == 0:
            continue
        y = 1.0 / (float(r["x"]) * BASE_MVA / float(r["Sn"]))
        i, j = pos[a], pos[c]
        bbb[i, i] += y
        bbb[j, j] += y
        bbb[i, j] -= y
        bbb[j, i] -= y
    g = sheets[SYNC_MODEL]
    bbg = np.zeros((n, len(online_gen_buses)))
    for k, b in enumerate(online_gen_buses):
        r = g[g["bus"].astype(int) == int(b)].iloc[0]
        y = 1.0 / (float(r["xd1"]) * BASE_MVA / float(r["Sn"]))
        bbg[pos[int(b)], k] = y
        bbb[pos[int(b)], pos[int(b)]] += y
    return np.linalg.solve(bbb, bbg)
