"""What one screening run simulates: an event, on a case with some units
replaced by inverter-based resources (IBRs)."""

from __future__ import annotations

from dataclasses import dataclass, field

#: Event kinds.
#:   gen_trip   a generating unit (synchronous, or an IBR that replaced it) trips
#:   gen_loss   a sudden loss of generation of a chosen size, represented by an
#:              equal sudden load pickup at one bus (under-frequency)
#:   load_trip  a large load (for example a data center) of a chosen size is
#:              served before the event and trips at the event (over-frequency)
EVENT_KINDS = ("gen_trip", "gen_loss", "load_trip")

#: Units that can be tripped or replaced (generator buses). Generator 39, the
#: equivalent of the external system, is excluded from both.
UNIT_BUSES = (30, 31, 32, 33, 34, 35, 36, 37, 38)

#: Default replacement order: ascending bus number. Printed on every report.
DEFAULT_IBR_ORDER = UNIT_BUSES

#: Default event buses for the sized events (bus 16 is near the electrical
#: middle of the case; bus 20 is a 138 kV load bus).
DEFAULT_LOSS_BUS = 16
DEFAULT_LOAD_TRIP_BUS = 20


@dataclass(frozen=True)
class Event:
    kind: str
    #: gen_trip: the unit's bus (30-38). Others: the bus where the MW are applied.
    bus: int
    #: MW for gen_loss and load_trip; ignored (taken from dispatch) for gen_trip.
    mw: float = 0.0

    def __post_init__(self):
        if self.kind not in EVENT_KINDS:
            raise ValueError(f"event kind must be one of {EVENT_KINDS}")
        if self.kind == "gen_trip":
            if int(self.bus) not in UNIT_BUSES:
                raise ValueError(f"gen_trip: choose a unit bus from {UNIT_BUSES} "
                                 "(generator 39 cannot be tripped)")
        elif not (0 < float(self.mw) <= 3000):
            raise ValueError(f"{self.kind}: size must be between 0 and 3,000 MW")

    @property
    def under_frequency(self) -> bool:
        return self.kind in ("gen_trip", "gen_loss")

    def label(self) -> str:
        if self.kind == "gen_trip":
            return f"Unit trip at bus {self.bus}"
        if self.kind == "gen_loss":
            return f"Generation loss {self.mw:,.0f} MW (bus {self.bus})"
        return f"Load trip {self.mw:,.0f} MW (bus {self.bus})"


@dataclass(frozen=True)
class Scenario:
    event: Event
    #: Units replaced by IBRs, in order (buses).
    ibr_units: tuple = field(default_factory=tuple)

    def __post_init__(self):
        units = tuple(int(b) for b in self.ibr_units)
        bad = [b for b in units if b not in UNIT_BUSES]
        if bad:
            raise ValueError(f"IBR replacement: buses {bad} are not replaceable units "
                             f"{UNIT_BUSES}")
        if len(set(units)) != len(units):
            raise ValueError("IBR replacement: a unit is listed twice")
        object.__setattr__(self, "ibr_units", units)


def ibr_units_for_step(step: int, order=DEFAULT_IBR_ORDER) -> tuple:
    """Units replaced at replacement step `step` (0 = none)."""
    order = tuple(int(b) for b in order)
    if not 0 <= step <= len(order):
        raise ValueError(f"replacement step must be 0..{len(order)}")
    return order[:step]
