"""Screening criteria and model settings.

Every default here is a generic screening value chosen for this tool. None of
them is the criterion of any ISO, RTO, utility, or regional underfrequency load
shedding (UFLS) program. Users can override all of them, and every report
prints the values it used.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields

#: Machine models whose units can be tripped or replaced.
SYNC_MODEL = "GENROU"

#: Inertia handling for generator 39 (the equivalent of the external system).
H39_MODES = ("standalone", "as_published")

#: IBR frequency support options in v0.1.
IBR_SUPPORT = ("none", "droop")

#: Load models for the time-domain simulation (active power part).
LOAD_MODELS = ("constant_current", "constant_impedance")


@dataclass
class Criteria:
    """Screening thresholds (Hz, Hz/s). Generic values, user-editable."""

    f_nominal_hz: float = 60.0
    #: First UFLS step. Margin = nadir - this value.
    ufls_first_step_hz: float = 59.5
    #: Over-frequency level to watch. Margin = this value - zenith.
    overfreq_limit_hz: float = 60.5
    #: A margin below this (but still positive) is "watch" instead of "OK".
    margin_watch_hz: float = 0.2
    #: RoCoF bands (absolute value), measured over `rocof_window_s`.
    rocof_watch_hz_s: float = 0.5
    rocof_flag_hz_s: float = 1.0
    rocof_window_s: float = 0.5
    #: High-voltage bands, per unit (pu), at the network buses. Peak: the highest
    #: voltage after the event. End: the highest voltage at the end of the run,
    #: counted only at buses that rose by more than `metrics.V_RISE_PU` (some
    #: buses of this case already sit above 1.05 pu before any event).
    v_peak_watch_pu: float = 1.10
    v_peak_flag_pu: float = 1.20
    v_end_watch_pu: float = 1.05
    v_end_flag_pu: float = 1.10

    def validate(self) -> None:
        f0 = self.f_nominal_hz
        if not (0 < self.ufls_first_step_hz < f0 < self.overfreq_limit_hz):
            raise ValueError("need 0 < UFLS first step < nominal < over-frequency limit")
        if self.margin_watch_hz < 0:
            raise ValueError("margin watch band must be zero or positive")
        if not (0 < self.rocof_watch_hz_s <= self.rocof_flag_hz_s):
            raise ValueError("need 0 < RoCoF watch <= RoCoF flag")
        if not (0.02 <= self.rocof_window_s <= 2.0):
            raise ValueError("RoCoF window must be between 0.02 s and 2 s")
        if not (1.0 <= self.v_peak_watch_pu <= self.v_peak_flag_pu <= 2.0):
            raise ValueError("need 1.0 <= peak-voltage watch <= peak-voltage flag <= 2.0 pu")
        if not (1.0 <= self.v_end_watch_pu <= self.v_end_flag_pu <= 2.0):
            raise ValueError("need 1.0 <= end-voltage watch <= end-voltage flag <= 2.0 pu")


@dataclass
class ModelSettings:
    """How the test case is modeled. Each choice is printed on the report."""

    #: "standalone": generator 39's inertia constant is set to the MVA-weighted
    #: average of the other units (the case behaves as an isolated area).
    #: "as_published": the case's own value (H = 50 s on 1,199 MVA), which makes
    #: the area behave as if tied to a much larger system.
    h39_mode: str = "standalone"
    load_model: str = "constant_current"
    #: Governor deadband, Hz (0 = the published governors, no deadband).
    gov_deadband_hz: float = 0.0
    ibr_support: str = "none"
    #: IBR droop, % (5 % = full output change for a 5 % frequency change).
    ibr_droop_pct: float = 5.0
    ibr_deadband_hz: float = 0.036
    #: Upward headroom of an IBR in droop mode, as a fraction of its rating
    #: (curtailed output). 0 means it can only reduce output (over-frequency).
    ibr_headroom: float = 0.10
    #: Upward governor headroom of every synchronous unit, as a fraction of its
    #: rating above its pre-event output. A negative value (default) keeps the
    #: published valve limits, so results match version 0.1.
    gov_headroom: float = -1.0
    #: Load frequency damping: % load change per % frequency change (0 = none,
    #: as in version 0.1; 1-2 is a common planning assumption).
    load_damping: float = 0.0
    #: Fast frequency response (FFR) from a dedicated battery. 0 MW = off.
    #: The battery injects ffr_mw at ffr_bus, starting ffr_delay_s after the
    #: frequency first falls below ffr_trigger_hz, reaching full output after
    #: a further ffr_ramp_s, and holding it to the end of the run.
    ffr_mw: float = 0.0
    ffr_bus: int = 16
    ffr_trigger_hz: float = 59.8
    ffr_delay_s: float = 0.1
    ffr_ramp_s: float = 0.15
    #: Two-way FFR: the same battery charges ffr_charge_mw after the frequency
    #: first rises above ffr_over_trigger_hz (over-frequency events), with the
    #: same delay and ramp. 0 MW = off.
    ffr_charge_mw: float = 0.0
    ffr_over_trigger_hz: float = 60.2
    #: Battery storage in droop mode (closed-loop, both directions). 0 MW = off.
    #: storage_mw is the discharge limit; storage_charge_mw the charge limit
    #: (negative = same as storage_mw). The droop is on the larger of the two.
    storage_mw: float = 0.0
    storage_charge_mw: float = -1.0
    storage_bus: int = 16
    storage_droop_pct: float = 5.0
    storage_deadband_hz: float = 0.036
    #: Battery energy check (off at 0 MWh). One energy store shared by the FFR
    #: battery and the storage plant: usable capacity, state of charge at the
    #: event, and how long the battery should be able to hold its end-of-run
    #: power (15 minutes is a generic screening assumption). Losses are ignored.
    battery_mwh: float = 0.0
    battery_soc_pct: float = 50.0
    battery_hold_min: float = 15.0
    #: Simulated time (s) and the time the event is applied (s).
    t_end_s: float = 20.0
    t_event_s: float = 1.0
    #: Integration step (s); one cycle at 60 Hz.
    step_s: float = 1 / 60

    @property
    def storage_cmw(self) -> float:
        """Storage charge limit, MW (resolves the 'same as discharge' default)."""
        return self.storage_mw if self.storage_charge_mw < 0 else self.storage_charge_mw

    @property
    def battery_on(self) -> bool:
        return self.ffr_mw > 0 or self.ffr_charge_mw > 0 or self.storage_on

    def battery_available_mwh(self, charging: bool) -> float:
        """Energy the battery can absorb (charging) or deliver (discharging)."""
        soc = self.battery_soc_pct / 100.0
        return self.battery_mwh * ((1.0 - soc) if charging else soc)

    @property
    def storage_on(self) -> bool:
        return self.storage_mw > 0 or self.storage_charge_mw > 0

    @property
    def storage_rating_mw(self) -> float:
        return max(self.storage_mw, self.storage_cmw)

    def validate(self) -> None:
        if self.h39_mode not in H39_MODES:
            raise ValueError(f"h39_mode must be one of {H39_MODES}")
        if self.load_model not in LOAD_MODELS:
            raise ValueError(f"load_model must be one of {LOAD_MODELS}")
        if self.ibr_support not in IBR_SUPPORT:
            raise ValueError(f"ibr_support must be one of {IBR_SUPPORT}")
        if not (0 <= self.gov_deadband_hz <= 0.5):
            raise ValueError("governor deadband must be between 0 and 0.5 Hz")
        if not (1.0 <= self.ibr_droop_pct <= 20.0):
            raise ValueError("IBR droop must be between 1 % and 20 %")
        if not (0 <= self.ibr_deadband_hz <= 0.5):
            raise ValueError("IBR deadband must be between 0 and 0.5 Hz")
        if not (0 <= self.ibr_headroom < 0.9):
            raise ValueError("IBR headroom must be between 0 and 0.9")
        if not (self.gov_headroom < 0 or self.gov_headroom <= 1.0):
            raise ValueError("governor headroom must be between 0 and 1 (negative = as published)")
        if not (0 <= self.load_damping <= 5):
            raise ValueError("load damping must be between 0 and 5 (% load per % frequency)")
        if not (0 <= self.ffr_mw <= 3000):
            raise ValueError("FFR size must be between 0 and 3,000 MW")
        if not (55.0 <= self.ffr_trigger_hz < 60.0):
            raise ValueError("FFR trigger must be between 55 and 60 Hz")
        if not (0 <= self.ffr_delay_s <= 2 and 0 <= self.ffr_ramp_s <= 5):
            raise ValueError("FFR delay must be 0-2 s and ramp 0-5 s")
        if not (0 <= self.ffr_charge_mw <= 3000):
            raise ValueError("FFR charge size must be between 0 and 3,000 MW")
        if not (60.0 < self.ffr_over_trigger_hz <= 65.0):
            raise ValueError("FFR over-frequency trigger must be above 60 Hz and at most 65 Hz")
        if not (0 <= self.storage_mw <= 3000):
            raise ValueError("storage size must be between 0 and 3,000 MW")
        if not (self.storage_charge_mw < 0 or self.storage_charge_mw <= 3000):
            raise ValueError("storage charge limit must be at most 3,000 MW (negative = same as discharge)")
        if not (1.0 <= self.storage_droop_pct <= 20.0):
            raise ValueError("storage droop must be between 1 % and 20 %")
        if not (0 <= self.storage_deadband_hz <= 0.5):
            raise ValueError("storage deadband must be between 0 and 0.5 Hz")
        if self.storage_on and self.storage_rating_mw <= 0:
            raise ValueError("storage needs a discharge or charge limit above 0 MW")
        if not (0 <= self.battery_mwh <= 100000):
            raise ValueError("battery energy must be between 0 and 100,000 MWh")
        if not (0 <= self.battery_soc_pct <= 100):
            raise ValueError("battery state of charge must be between 0 % and 100 %")
        if not (0 < self.battery_hold_min <= 1440):
            raise ValueError("battery hold time must be above 0 and at most 1,440 minutes")
        if self.battery_mwh > 0 and not self.battery_on:
            raise ValueError("battery energy is set but no battery is on: set an FFR or storage size")
        if not (self.t_event_s > 0 and self.t_end_s >= self.t_event_s + 5):
            raise ValueError("need event time > 0 and at least 5 s simulated after the event")


@dataclass
class Settings:
    criteria: Criteria = field(default_factory=Criteria)
    model: ModelSettings = field(default_factory=ModelSettings)

    def validate(self) -> "Settings":
        self.criteria.validate()
        self.model.validate()
        return self

    def to_dict(self) -> dict:
        return {"criteria": asdict(self.criteria), "model": asdict(self.model)}

    @classmethod
    def from_dict(cls, data: dict | None) -> "Settings":
        data = data or {}
        unknown = set(data) - {"criteria", "model"}
        if unknown:
            raise ValueError(f"unknown settings section(s): {sorted(unknown)}")
        out = cls()
        for section, obj in (("criteria", out.criteria), ("model", out.model)):
            vals = data.get(section) or {}
            names = {f.name for f in fields(obj)}
            bad = set(vals) - names
            if bad:
                raise ValueError(f"unknown {section} setting(s): {sorted(bad)}")
            for k, v in vals.items():
                setattr(obj, k, type(getattr(obj, k))(v))
        return out.validate()
