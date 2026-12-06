# Changelog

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
