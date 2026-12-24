# Changelog

## 0.3.0

Two-way battery support. All new options are off by default, so default results are
the same as in 0.1 and 0.2.

* **Two-way fast frequency response (FFR):** the FFR battery can now also charge after
  over-frequency events, such as a large data-center trip (`--ffr-charge-mw`,
  `--ffr-over-trigger`, default 60.2 Hz, a generic screening value). It uses the same
  delay and ramp as discharging. Validated against a run without FFR (identical up to
  the trigger), a hand calculation of settling, and the low-order model.
* **Battery storage in droop mode** (`--storage-mw`, `--storage-charge-mw`,
  `--storage-bus`, `--storage-droop`, `--storage-deadband`): a generic battery plant,
  idle before the event, that discharges when frequency falls and charges when it
  rises, in proportion to the deviation, within separate discharge and charge limits.
  Validated against the droop hand calculation in both directions, the charge limit,
  and the low-order model.
* The dashboard's event details show the FFR direction (discharge or charge) and the
  storage output (peak and at the end); the Settings view lists both options.
* The low-order check model includes two-way FFR and storage droop.
* **Play the event:** a ▶ Play event button on every frequency chart draws the
  frequency over time, with a moving dot and a readout of time, frequency and RoCoF over
  the last 0.5 s; it pauses briefly at the nadir or zenith. Curves and trend points draw
  in, heat-map cells fade in by IBR share, and the summary cards count up to their values
  (off when the device asks for reduced motion).
* **Clickable network map:** hover or select a unit to see its rating, output, inertia
  and what happens if it trips; selecting a unit shows its unit-trip trace and results.
  An **If each unit trips** mode marks every unit with its trip result (✓ OK, ! watch,
  ✕ flag). Selecting a scan's event bus (16 or 20) opens that scan. A battery symbol marks
  the FFR and storage buses.
* **Command builder** in Settings: choose the event, bus, size, IBR step, frequency
  support, system options and thresholds, and copy the exact `freqresponse-screen run`
  command (the dashboard itself cannot run simulations). It starts with the report's
  settings, writes only options that differ from the defaults, and warns about values
  outside the case's limits.
* `render` gives a plain error message when the results file is missing or is not a
  FreqResponse-Screen JSON file (it showed a Python traceback before).
* PyPI page: links to the live demo, changelog, issues, discussions and both DOIs.
* README animation re-recorded from the current dashboard.
* **Dataset version 1.1:** a fifth configuration with a two-way battery.

Two-way battery support was suggested in a LinkedIn discussion of the 0.2.0 release.
Thank you to everyone who joined in; ideas for the next version are welcome in
[GitHub Discussions](https://github.com/ishaibu/freqresponse-screen/discussions).

## 0.2.0

New frequency support and realism options, a trend chart, a phone menu, a Colab
notebook and a published dataset. All new options are off by default, so default
results are the same as in 0.1.

* **Fast frequency response (FFR):** a dedicated battery (`--ffr-mw`, `--ffr-bus`,
  `--ffr-trigger`, `--ffr-delay`, `--ffr-ramp`) that injects power when frequency
  falls below a trigger (default 59.8 Hz). Validated against a run without FFR (identical
  up to the trigger), a hand calculation of settling, and the low-order model.
* **Governor headroom** (`--gov-headroom`): limits each governor to a fraction of its
  rating above its pre-event output, instead of the case's wide published limits.
* **Load frequency damping** (`--load-damping`, % load per % frequency).
* **Trend chart** in both scan views: nadir (or zenith) and RoCoF against IBR share
  for the selected event size, with thresholds.
* Heat-map cells for loss of synchronism name the generator (`sync·34`); a
  "How to read this map" note under each map.
* **Phone and tablet layout** like the other suite tools: tagline under the name, the
  tab row starts at Overview, and an **All ▾** menu with every view, Show main event,
  Print / PDF, Download CSV and the Auto / Light / Dark theme.
* **Phone layout of the scan maps:** on phones the map turns sideways (IBR share as
  rows, event size as columns) so it fits the screen without sideways scrolling; summary
  cards show as a two-column grid; the tab row fades at the edges when more tabs are there.
* Chart labels (thresholds, nadir or zenith) are placed where they do not cross a curve
  or point; when no clear spot exists they move to the legend under the chart.
* Dashboard footer: the software DOI and the dataset DOI are clickable links.
* The low-order check model includes governor headroom, load damping and FFR.
* **Google Colab notebook** (`examples/colab_quickstart.ipynb`) and an Open in Colab badge.
* **Dataset** of all scans (base, IBR droop, 200 MW FFR, realistic headroom and damping)
  on Zenodo with its own DOI.
* README opens with an animated dashboard preview linked to the live demo.
* PyPI releases are published from GitHub with Trusted Publishing.
* `CONTRIBUTING.md`, issue templates and a Discussions link.

## 0.1.1

* Zenodo DOI (all versions: 10.5281/zenodo.24898826) in the dashboard footer, `CITATION.cff` and README.
* README badges: tests, PyPI version, Python, license, demo, DOI.
* Automated tests on GitHub Actions (Python 3.11, 3.12, 3.13).
* Parallel runs (`--jobs`) limit each worker to one math-library thread, fixing
  out-of-memory errors with many workers on Windows.
* Print / PDF: always light colors, tables fit the page, map on the first page.
* Loss of synchronism names the generator that pulled out of step.
* Runs that fail numerically no longer report a power step of 0 MW.

## 0.1.0

First release.

* Time-domain frequency response screening of the IEEE 39-bus case in ANDES.
* Events: unit trip, generation loss of a chosen size, and large-load trip
  (over-frequency).
* IBR replacement of synchronous units, one unit at a time in a printed order, with
  IBR frequency support off or plant-level droop (deadband and headroom).
* Generator 39 inertia modes: standalone (default) and as published.
* Metrics: nadir or zenith, RoCoF (window), settling frequency, margin to the first
  UFLS step or over-frequency limit; OK / watch / flag / not solved, with reasons.
* Scans of event size against IBR share, shown as heat maps.
* Independent checks: swing-equation initial RoCoF and a low-order frequency
  response model.
* Self-contained HTML dashboard (light and dark mode, phone layout, Print / PDF,
  Download CSV), plus JSON and CSV outputs.
