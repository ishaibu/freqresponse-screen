# FreqResponse-Screen

[![tests](https://github.com/ishaibu/freqresponse-screen/actions/workflows/tests.yml/badge.svg)](https://github.com/ishaibu/freqresponse-screen/actions/workflows/tests.yml)
[![PyPI](https://img.shields.io/pypi/v/freqresponse-screen?cacheSeconds=3600)](https://pypi.org/project/freqresponse-screen/)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](https://pypi.org/project/freqresponse-screen/)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-green)](https://github.com/ishaibu/freqresponse-screen/blob/main/LICENSE)
[![Interactive demo](https://img.shields.io/badge/demo-open%20in%20browser-0a9396)](https://ishaibu.github.io/freqresponse-screen/demo/)
[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/ishaibu/freqresponse-screen/blob/main/examples/colab_quickstart.ipynb)
[![Software DOI](https://img.shields.io/badge/software%20DOI-10.5281%2Fzenodo.24898826-blue)](https://doi.org/10.5281/zenodo.24898826)
[![Dataset DOI](https://img.shields.io/badge/dataset%20DOI-10.5281%2Fzenodo.25109331-blue)](https://doi.org/10.5281/zenodo.25109331)

[![FreqResponse-Screen dashboard: a 600 MW load trip on the IEEE 39-bus case, the buses with high voltage on the network map, and the frequency under four support options. Click to open the live demo.](https://raw.githubusercontent.com/ishaibu/freqresponse-screen/main/docs/images/dashboard-demo.gif)](https://ishaibu.github.io/freqresponse-screen/demo/)

**How much frequency margin is left as inverter-based resources replace synchronous generators?**

FreqResponse-Screen is an open-source frequency response screening tool. After a
sudden loss of generation or load, it shows how low (or high) frequency goes, how
fast it changes, where it settles, and how much margin is left before the first step
of underfrequency load shedding (UFLS). It runs time-domain simulations of the
IEEE (Institute of Electrical and Electronics Engineers) 39-bus test system in
[ANDES](https://github.com/CURENT/andes) and shows how the answers change as
inverter-based resources (IBRs), such as solar, wind and battery plants, replace
synchronous units and the system loses inertia and governor response.

Use it to find the events and IBR shares where frequency response gets tight, to
compare frequency support options (IBR droop, a two-way fast frequency response
battery, battery storage in droop mode, governor headroom, load damping), to see whether
a load trip also pushes bus voltages too high, to check how long a battery can hold its
response, and to teach or learn how inertia, governors and droop shape a frequency event. Results open in an interactive dashboard: play an event
over time, select any unit on the network map to see what happens if it trips, and
build the command for your next run.

No install needed to try it: open the [live demo](https://ishaibu.github.io/freqresponse-screen/demo/)
or run it in [Google Colab](https://colab.research.google.com/github/ishaibu/freqresponse-screen/blob/main/examples/colab_quickstart.ipynb).

For each event it reports:

| Output | Meaning |
|---|---|
| Frequency nadir (or zenith) | Lowest (or highest) center-of-inertia frequency after the event, and when it occurs |
| RoCoF (rate of change of frequency) | The largest average rate over any 0.5 s window after the event |
| Settling frequency | Mean frequency over the last 2 s of the run |
| Margin | Nadir minus the first UFLS step (under-frequency), or the over-frequency limit minus the zenith |
| Highest bus voltage | The peak after the event (bus, time, rise from its pre-event value) and the highest at the end of the run |
| Local RoCoF | The largest RoCoF at any bus, for information |
| Battery power and energy | When a battery is on: FFR + storage power, energy moved, energy per minute held and, optionally, how long it can hold |
| Result | OK, watch, flag, or not solved, with the reasons |

**Scope.** FreqResponse-Screen is a screening tool: it shows where a detailed
frequency study is worth doing. It does not replace interconnection, planning or
compliance studies. Its default thresholds are generic screening values chosen for
this tool, not the criteria of any independent system operator (ISO), regional
transmission organization (RTO), utility or regional UFLS program, and you can change
all of them.

## Install

Python 3.11 or newer.

```bash
pip install freqresponse-screen
```

## Quick start

```bash
freqresponse-screen run --jobs 2
```

This simulates 140 scenarios, plus 4 for the comparison of support options (about 10 to 20 minutes on a 2-core test machine with `--jobs 2`; more jobs on more cores is faster)
and writes `freqresponse_report.html`, a self-contained dashboard (no internet
needed). Open it in any browser.

Each parallel job uses about 0.3 to 0.5 GB of memory. About half your processor
count is a good starting value for `--jobs` (for example `--jobs 6` on a 16-thread
laptop with 16 GB of memory).

Faster first look, without the two scans (about 1 to 3 minutes; add `--no-compare` to
skip the comparison of support options too):

```bash
freqresponse-screen run --no-scan
```

More examples:

```bash
# 800 MW generation loss with four units replaced by IBRs that provide droop
freqresponse-screen run --event gen_loss --mw 800 --ibr-step 4 --ibr-support droop --no-scan

# Same event with a 200 MW fast frequency response (FFR) battery
freqresponse-screen run --event gen_loss --mw 800 --ibr-step 5 --ffr-mw 200 --no-scan

# Two-way battery: a 500 MW data-center trip with 200 MW of FFR charging above 60.2 Hz
freqresponse-screen run --event load_trip --mw 500 --ffr-charge-mw 200 --no-scan

# The same trip, compared under three support options (Compare support view)
freqresponse-screen run --event load_trip --mw 600 --ibr-step 7 --compare none ibr_droop ffr --no-scan

# Can the battery hold its power? 200 MW / 800 MWh, 95 % charged when the load trips, 15 minutes
freqresponse-screen run --event load_trip --mw 600 --ibr-step 7 --ffr-charge-mw 200 --battery-mwh 800 --battery-soc 95 --battery-hold 15 --no-scan

# Battery storage in droop mode (200 MW both ways, 5 % droop) after a unit trip
freqresponse-screen run --storage-mw 200 --no-scan

# Realistic governor headroom (10 %) and load damping (1 % load per % frequency)
freqresponse-screen run --gov-headroom 0.10 --load-damping 1.0 --no-scan

# 500 MW data-center trip (over-frequency) with a 36 mHz governor deadband
freqresponse-screen run --event load_trip --mw 500 --gov-deadband 0.036 --no-scan

# Your own thresholds and settings, plus JSON (JavaScript Object Notation) and CSV (comma-separated values) outputs
freqresponse-screen run --settings examples/settings_example.yaml --json results.json --csv results.csv

# Rebuild a dashboard from saved results
freqresponse-screen render results.json --out report.html
```

Run `freqresponse-screen run --help` for every option.

## What the dashboard shows

* **Overview**: the main event's key numbers, its frequency trace with the
  threshold and an independent low-order model check, the highest and lowest bus
  voltage, and the network map with the event location and the units replaced by IBRs.
  The map's **Bus voltage** mode shows which buses peak at or above the watch value.
  **Play event** draws the frequency and voltage curves together.
* **Reading values**: point at any curve, or touch and drag, to see the time (or IBR share)
  and the value on both axes. With the keyboard, select a chart with Tab and use the left
  and right arrow keys (Shift for larger steps, Esc to clear).
* **Scan: generation loss** and **Scan: load trip**: heat maps of event size against
  IBR share. Each cell is one simulation; select a cell to see its trace and a trend
  chart of nadir (or zenith) and RoCoF against IBR share for that event size. A cell
  marked `sync·34` means the generator at bus 34 lost synchronism.
  The value shown can be the margin, nadir or zenith, RoCoF, settling, highest bus
  voltage (peak or end), local RoCoF or the overall result.
* **Compare support**: the main event under 2 to 4 support options, as overlaid traces
  and a table (frequency, voltage, battery power, energy and hold time).
* **Unit trips**: every unit tripped on its own.
* **Validation**: hand calculation and low-order model checks of the main event.
* **Settings & assumptions**: the criteria and model settings used, the IBR share at
  each step, pre-event dispatch, assumptions, limitations, and any simulations that
  did not solve.

Print / PDF (Portable Document Format) and Download CSV buttons are in the header;
on phones they are in the **All ▾** menu with every view.
The dashboard adapts to desktops, tablets and phones, and has a light/dark switch
(Auto follows the device setting; the choice is remembered in that browser).

## Method

### Case

The IEEE 39-bus case shipped with ANDES (`ieee39/ieee39_full.xlsx`): GENROU
(round-rotor synchronous machine) models, TGOV1N steam turbine-governors (5 %
droop), IEEEX1 exciters and IEEEST power system stabilizers. The
generator trip already in that file (generator 1 at 12 s) is removed.

**Generator 39** represents the rest of the interconnection in the original case,
with an inertia constant H of 50 s on 1,199 MVA (megavolt-ampere). It holds about two-thirds of the
case's stored rotating energy, so the area behaves as part of a much larger system.
Two modes are offered:

| Mode | Generator 39 inertia | Use |
|---|---|---|
| `standalone` (default) | MVA-weighted average of the other nine units (about 3.2 s) | The case behaves as an isolated area; the effect of losing inertia is visible |
| `as_published` | 50 s, as in the case data | Compare with the original data |

Generator 39 is never tripped or replaced. (Tripping it does not converge even in a
load flow, because it is the slack bus.)

### Events

| Event | How it is modeled | Frequency |
|---|---|---|
| `gen_trip` | A unit at buses 30 to 38 trips with its governor, exciter and stabilizer (or, if replaced, the IBR trips) | Under |
| `gen_loss` | A loss of generation of a chosen size, represented by an equal sudden load pickup at one bus (default bus 16) | Under |
| `load_trip` | A large load (for example a data center) of a chosen size is served before the event by generator 39 and disconnects at the event (default bus 20) | Over |

The load-trip size is limited to about 660 MW in this case, so generator 39's
governor stays below its valve limit before the event.

### IBR replacement

Units are replaced whole, one at a time, in a fixed order (default: buses 30, 31,
..., 38; change it with `--ibr-order`). A replaced unit loses its inertia, governor,
exciter and stabilizer; the IBR keeps the unit's MVA rating and dispatch. The IBR
share is the dispatch of the replaced units divided by the total pre-event
generation, and is printed for every step in the report.

IBRs use the Western Electricity Coordinating Council (WECC) generic renewable
energy models in ANDES: REGCA1 (generator/converter), REECA1 (electrical control)
and REPCA1 (plant control), with the ANDES example parameters and plant voltage
control from the WECC Solar Photovoltaic (PV) Plant
Modeling and Validation Guideline (2019) example invocation. These are illustrative
values, not any manufacturer's model.

IBR frequency support options:

* `none` (default): IBRs hold their output.
* `droop`: plant-level droop (default 5 %) with a deadband (default 36 mHz). Upward
  response is limited by a headroom setting (default 10 % of rating, meaning the plant
  runs curtailed). The plant power loop has a closed-loop time constant of about 1 s.

Grid-forming control is not modeled.

### Frequency support and headroom options

All of these are off by default, so default frequency results are the same as in versions 0.1 to 0.3.

| Option | What it does |
|---|---|
| `--ffr-mw 200` (with `--ffr-bus`, `--ffr-trigger`, `--ffr-delay`, `--ffr-ramp`) | A dedicated fast frequency response (FFR) battery. When the frequency first falls below the trigger (default 59.8 Hz), it starts injecting after the delay (default 0.1 s) and reaches full output after the ramp (default 0.15 s), held to the end of the run. Discharges after under-frequency events |
| `--ffr-charge-mw 200` (with `--ffr-over-trigger`) | Two-way FFR: the same battery charges after over-frequency events (such as a large data-center trip). When the frequency first rises above the over-frequency trigger (default 60.2 Hz, a generic screening value), it starts charging with the same delay and ramp |
| `--storage-mw 200` (with `--storage-charge-mw`, `--storage-bus`, `--storage-droop`, `--storage-deadband`) | Battery storage in droop mode: idle before the event, then discharges when frequency falls and charges when it rises, in proportion to the deviation beyond the deadband (default 5 % droop, 36 mHz deadband, bus 16). The charge limit defaults to the discharge limit |
| `--gov-headroom 0.10` | Limits each governor to 10 % of its unit's rating above its pre-event output (default: the published valve limits, which are wide) |
| `--load-damping 1.0` | Load frequency damping: 1 % load change per 1 % frequency change (default 0) |

How FFR is simulated: an event is run once without FFR to find when the
center-of-inertia frequency first crosses the trigger (below nominal for
under-frequency events, above nominal for over-frequency events), then again with the
battery switched from that time. Up to the trigger both runs are identical, so this
equals a battery acting on the measured frequency. The battery is five equal power
steps switched on over the ramp time; it has no current or reactive-power limits. The
steps follow the load model, so with constant-current loads the power moves with the
bus voltage: a 200 MW setting gave up to about 204 MW after the 600 MW load trip. Why both directions: losing generation pulls frequency down,
losing a large load pushes it up, and a battery's controls have to be set for both
before the event.

How storage droop is simulated: a generic battery plant (REGCA1 + REECA1 + REPCA1) with
zero output before the event, on its own bus behind a step-up transformer, with
closed-loop droop in both directions and output limited to the discharge and charge
limits. Its reactive power is held constant, so it adds only its active-power droop.
ANDES 2.0.0's REECA1 model cannot charge (its lower active-current limit is fixed at
zero), so the tool sets that limit to the negative current limit for this plant only.
FFR is a pre-set step (fast, fixed size); storage
droop is proportional (it grows with the deviation): the two can be used together.

Load damping is applied as an equal per-unit damping on the synchronous machines in
service, which has the same effect on the system frequency as frequency-dependent
load. With little governor headroom and no load damping, frequency may not stop
falling after a large loss: that is the expected physics, not an error.

### Battery energy and hold time

The simulation covers 19 s after the event; a battery may have to hold its response for
minutes. The two are checked separately. This check is off by default; `--battery-mwh`
turns it on, for one energy store shared by the FFR battery and the storage plant.

| Setting | Default |
|---|---|
| `--battery-mwh` | 0 (off) |
| `--battery-soc`, state of charge at the event | 50 % |
| `--battery-hold`, time to hold the end-of-run power | 15 minutes (a generic assumption, not a standard or market rule) |

* Room to charge = capacity × (1 − state of charge). Energy to discharge = capacity ×
  state of charge. Losses are ignored.
* Time it can hold = room (or energy) ÷ power at the end of the run. Less than the time
  asked for is a **watch**. The frequency result does not change, because the battery
  does deliver its power in the first seconds.
* If the battery fills or empties within the simulated time, it is switched off from that
  moment and the result is a **flag**.
* A battery that is already full (load trip) or empty (generation loss) gives no support, and
  is a **flag**. The 600 MW load trip at 71.8 % IBR share then peaks at 60.63 Hz, about as with
  no battery (60.64 Hz), instead of 60.44 Hz with 200 MW FFR + 200 MW storage droop.

Example: a 200 MW / 800 MWh battery at 95 % has 800 × 0.05 = 40 MWh of room. Charging at
200 MW for 15 minutes needs 200 × 15/60 = 50 MWh, so it can hold for 40 ÷ 200 × 60 = 12
minutes: watch. It passes at 93.75 % or below.

With a battery on, the report always lists its power (FFR + storage = total), the energy
moved in the run and the energy needed per minute held.

### Loads

Constant current for active power and constant impedance for reactive power during
the simulation. Constant-power loads are not offered: they failed numerically in
testing. By default load has no frequency dependence (no load damping), which makes
the nadir conservative; see `--load-damping`. Because load depends on voltage, the electrical power step the
machines see right after an event is smaller than the event size; the report shows
both.

### Frequency and metrics

Frequency is the center-of-inertia (COI) frequency of the synchronous machines in
service after the event (inertia-weighted average rotor speed). Local bus frequencies
differ from it during the first second, so the report also gives the largest local RoCoF.
Each bus frequency is estimated from the machine speeds with the frequency divider formula
(F. Milano and Á. Ortega, "Frequency Divider," IEEE Transactions on Power Systems, vol. 32,
no. 2, pp. 1493–1501, 2017, [doi:10.1109/TPWRS.2016.2569563](https://doi.org/10.1109/TPWRS.2016.2569563)),
with series reactances and each machine's transient reactance. Local RoCoF is information
only: it does not change the result.

| Metric | Definition |
|---|---|
| Nadir / zenith | Minimum (under-frequency event) or maximum (over-frequency event) COI frequency after the event |
| RoCoF | Largest absolute average rate of change over any window of `rocof_window_s` (default 0.5 s) starting at or after the event |
| Initial RoCoF | Slope over the first 50 ms, compared with the swing equation (see Verification) |
| Settling frequency | Mean over the last 2 s; marked "still moving" if it changed more than 0.01 Hz over the last 5 s |
| Margin | Nadir minus the first UFLS step, or the over-frequency limit minus the zenith. Negative means the threshold was crossed. UFLS action itself is not simulated |
| Highest voltage, peak | The highest voltage at any of the 39 network buses after the event, with its bus, time, rise from its pre-event value and total time above the watch value |
| Longest time above the watch value | The longest total time any network bus spends above the peak watch voltage (default 1.10 pu), with its bus. Often a different bus from the one with the highest peak. For information: it does not change the result |
| Highest voltage, end | The highest voltage at the end of the run among buses that rose by more than 0.01 per unit (pu). 21 of the 39 buses of this case sit above 1.05 pu before any event, so a plain limit would mark every run |
| Local RoCoF | The RoCoF definition above, applied to each bus frequency; the largest is reported |

### Default screening criteria

Generic values chosen for this tool. Change them with `--ufls`, `--overfreq` or a
settings file. Every report prints the values it used.

| Setting | Default |
|---|---|
| First UFLS step | 59.5 Hz |
| Over-frequency limit | 60.5 Hz |
| Margin watch band | 0.2 Hz (a positive margin below this is "watch") |
| RoCoF watch / flag | 0.5 / 1.0 Hz/s |
| RoCoF window | 0.5 s |
| Peak bus voltage watch / flag | 1.10 / 1.20 pu (`--v-peak-watch`, `--v-peak-flag`) |
| End-of-run bus voltage watch / flag | 1.05 / 1.10 pu (`--v-end-watch`, `--v-end-flag`) |
| Low bus voltage at the end, watch | below 0.90 pu |

For context on the voltage values: NERC (North American Electric Reliability Corporation)
Reliability Standard PRC-024-4, Attachment 2, gives minimum no-trip times for the Eastern,
Western and ERCOT (Electric Reliability Council of Texas) interconnections of 1.00 s at
1.10 pu and above, 0.50 s at 1.15 pu, 0.20 s at 1.175 pu and 0.00 s at 1.200 pu, at the high
side of the generator step-up transformer. It applies to protection settings of synchronous
generators, type 1 and 2 wind resources and synchronous condensers. This tool does not
apply that curve, does not add up times against it, and does not show compliance with it.

### Results

| Result | When |
|---|---|
| OK | All thresholds met |
| Watch | Margin under the watch band, RoCoF at or above the watch value, a bus voltage below 0.90 pu at the end of the run, a high bus voltage at or above a watch value, or a battery that cannot hold its power for the time asked for |
| Flag | Threshold crossed, RoCoF at or above the flag value, a high bus voltage at or above a flag value, a battery that fills or empties during the run, or loss of synchronism (a rotor angle more than 180 degrees from the COI angle) |
| Not solved | The simulation failed numerically after retries with finer time steps (8.3 ms and 2.1 ms) |

The overall result is the worst of three: **frequency** (margin, RoCoF, low voltage at the
end: the whole result in versions 0.1 to 0.3), **voltage** and **battery**. Each is listed
separately in the dashboard and the CSV file, so results can be compared with earlier versions.

A settings file (YAML, a plain-text format) has two sections, `criteria` and `model`; see
[`examples/settings_example.yaml`](examples/settings_example.yaml).

## Verification

The test suite (`pytest`) checks the simulation against hand calculations and an
independent model:

* **Inertia online**: the kinetic energy of the machines in service equals the sum of
  H × S from the case tables.
* **Initial RoCoF**: the slope over the first 50 ms matches the swing equation
  RoCoF = ΔP · f0 / (2 · Ek) within 12 %, with ΔP the electrical step the machines
  see and Ek the kinetic energy in service.
* **Low-order model**: a separate model built from the case tables (one rotating mass,
  each governor as its own block, IBR droop as a lag) agrees on the settling
  frequency within 0.03 Hz. It holds the power step constant and has no voltage
  effects, so its nadir is deeper; the ANDES nadir must lie between 60 % and 105 % of
  its deviation.
* **Analytic checks of the low-order model**: settling Δf = ΔP · R / S · f0 and initial
  RoCoF for a single unit; a governor deadband shifts settling by the deadband.
* **Governor deadband**: a 36 mHz deadband lowers the ANDES settling frequency by
  20 to 50 mHz.
* **IBR droop**: the steady-state IBR power change matches the droop formula
  ΔP = (Δf − deadband) / f0 / droop × S within 12 %, and the upward response stays
  within the headroom.
* **Over-frequency**: a load trip raises frequency, and IBRs without support hold
  their output.
* **Defaults unchanged**: with the new options off, the bus 38 unit trip still gives
  a nadir of 59.769 Hz and settling of 59.797 Hz, as in version 0.1.
* **Governor headroom**: valve limits equal the pre-event output plus the headroom
  (hand calculation); ample headroom changes nothing; with scarce headroom and load
  damping, ANDES and the low-order model agree on settling within 0.05 Hz.
* **Load damping**: the settling deviation shrinks by β / (β + D), with β the
  governor gain (sum of S / R) and D = damping × load, within 0.01.
* **Fast frequency response**: the run with FFR is identical to the run without it
  up to the trigger (within 10⁻⁶ Hz); the trigger time is where the run without FFR
  crosses the trigger; the settling deviation shrinks by about (ΔP − P_FFR) / ΔP; and
  ANDES agrees with the low-order model (which finds its own trigger time) on
  settling within 0.03 Hz.
* **Two-way FFR**: the same checks for charging after a 600 MW load trip (trigger
  60.1 Hz in the test): identical up to the trigger, the trigger time where the run
  without FFR crosses it, the settling rise shrinking by about (|ΔP| − P_charge) / |ΔP|,
  and agreement with the low-order model within 0.03 Hz. A load trip that stays below
  the trigger does not charge, and charging is ignored for under-frequency events.
* **Storage droop**: the battery is idle before the event; its steady output matches the
  droop hand calculation (|Δf| − deadband) / (R × f₀) × rating within 3 % in both
  directions (discharging after the bus 38 unit trip, charging after the 600 MW load
  trip); the settling shift matches its output divided by the system's effective gain;
  the charge limit holds (3 MW in the test); a 1 MW battery changes nothing; and ANDES
  agrees with the low-order model on settling within 0.03 Hz.

* **High bus voltage**: each band and the "rose by more than 0.01 pu" rule against made-up
  voltage traces with known answers; the peak equals the largest value in the raw results.
* **Local bus frequency**: every bus is a weighted average of machine speeds (weights sum
  to 1); the current balance at bus 38 by hand; and an independent check against the rate
  of change of the simulated voltage angles: within 20 mHz at every bus and 3 mHz on
  average (800 MW generation loss, three units replaced).
* **Battery energy**: 200 MW for 60 s = 3.33 MWh; hold times of 12, 15 and 120 minutes at
  95, 93.75 and 50 % charge for the example above; the run's energy against a hand
  calculation within 1 %; a full battery gives no power, for FFR, storage and both; setting an energy that is enough changes nothing in the
  simulation; and a battery that fills up stops within 0.003 MWh of its room, with the run
  identical up to that moment.
* **Comparison of support options**: each option equals the same case run on its own.
* **Frequency results unchanged from 0.3.0**: checked over all 700 dataset simulations.

The dashboard's Validation view shows the same checks for the main event.

## Assumptions and limitations

* Screening only. Results do not show compliance with any standard, including North
  American Electric Reliability Corporation (NERC)
  BAL-003-2 (Frequency Response and Frequency Bias Setting) or PRC-006-5 (Automatic
  Underfrequency Load Shedding). Those standards govern balancing-authority frequency
  response obligations and UFLS program design; this tool computes neither.
* One test case (IEEE 39-bus, ANDES data). Network import is not offered yet.
* Governor headroom is as published by default: wide on units 30 to 38, which favors
  the nadir. Set `--gov-headroom` for a realistic limit.
* No load frequency dependence by default (`--load-damping` adds it); no UFLS or
  over-frequency protection action.
* IBR models are generic with illustrative parameters; no grid-forming control.
* Voltage results come from a positive-sequence simulation with one-cycle steps. They do not
  show switching or other fast transient overvoltages, transformer saturation, tap changers,
  capacitor or reactor switching, or equipment tripping on high voltage.
* The 600 MW load is modeled at unity power factor; a load that also draws reactive power
  would raise voltage more when it trips.
* Battery energy uses usable capacity and ignores losses, temperature and power limits near
  full or empty. Holding the end-of-run power is an assumption: in practice other resources
  take over and the need changes with time.
* The FFR battery is idealized: no current or reactive-power limits;
  it acts on the center-of-inertia frequency, not a local measurement.
* The storage battery uses generic models with illustrative parameters; no
  inertia or grid-forming control, and no voltage control (constant reactive
  power).
* Generation loss of a chosen size is a load pickup at one bus, not a specific unit.
* With many units replaced, large events can cause loss of synchronism or voltage
  problems near the event; these are reported (flag or watch) rather than hidden.
  Some extreme cases do not solve numerically and are listed in the report.
* Results use the COI frequency, which hides local differences in the first second. The local
  RoCoF is an estimate that neglects resistances, line charging, loads and IBR controls.

## Dataset

All the scans behind the demo and the frequency support comparisons (base case, IBR
droop, a 200 MW FFR battery, realistic headroom with load damping, and, from version
1.1, a two-way battery: 5 × 140 simulations) are published on Zenodo as CSV and JSON with a data dictionary:
[doi:10.5281/zenodo.25109331](https://doi.org/10.5281/zenodo.25109331).

## Run it in Google Colab

[Open the notebook](https://colab.research.google.com/github/ishaibu/freqresponse-screen/blob/main/examples/colab_quickstart.ipynb)
to install the tool, run a screening, view the dashboard and compare frequency
support options in your browser, without installing anything.

## Abbreviations

| Abbreviation | Meaning |
|---|---|
| COI | Center of inertia |
| BESS | Battery energy storage system |
| CSV | Comma-separated values |
| ERCOT | Electric Reliability Council of Texas |
| FFR | Fast frequency response: a fast, pre-set power change from a battery when frequency crosses a trigger (injection when it falls; charging when it rises, in two-way FFR) |
| H | Inertia constant (seconds) |
| IBR | Inverter-based resource |
| IEEE | Institute of Electrical and Electronics Engineers |
| ISO | Independent system operator |
| MVA, MW, MW·s, MWh | Megavolt-ampere, megawatt, megawatt-second, megawatt-hour (3,600 MW·s) |
| NERC | North American Electric Reliability Corporation |
| pu | Per unit |
| RoCoF | Rate of change of frequency |
| RTO | Regional transmission organization |
| UFLS | Underfrequency load shedding |
| WECC | Western Electricity Coordinating Council |

## How to cite

If you use FreqResponse-Screen, please cite it, and the dataset if you use it:

> Ibrahim, S. (2026). *FreqResponse-Screen: frequency response screening as
> inverter-based resources replace synchronous generators* (Version 0.4.1) [Computer
> software]. Zenodo. https://doi.org/10.5281/zenodo.24898826

> Ibrahim, S. (2026). *FreqResponse-Screen: frequency response scans of the IEEE
> 39-bus system as inverter-based resources replace synchronous generators* (Version 1.2)
> [Data set]. Zenodo. https://doi.org/10.5281/zenodo.25109331

These DOIs always point to the latest version; each version also has its own DOI on its
Zenodo page. GitHub's "Cite this repository" button (from
[`CITATION.cff`](CITATION.cff)) gives APA and BibTeX.

## Acknowledgments

Simulation by ANDES (H. Cui, F. Li, K. Tomsovic, "Hybrid Symbolic-Numeric Framework
for Power System Modeling and Analysis," IEEE Transactions on Power Systems, 2021).
The low-order check follows the system frequency response model of P. M. Anderson
and M. Mirheydar, "A Low-Order System Frequency Response Model," IEEE Transactions on
Power Systems, 1990. The network drawing and the unit-replacement method are shared
with IBR-FaultScreen by the same author.

## License

GPL-3.0-or-later. See [`LICENSE`](https://github.com/ishaibu/freqresponse-screen/blob/main/LICENSE).

Developed by Shaibu Ibrahim, P.E.
