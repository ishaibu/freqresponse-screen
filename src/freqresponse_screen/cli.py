"""Command line: freqresponse-screen run | render."""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys

from . import __version__

EPILOG = ("Screening only: results are not a study. Thresholds are generic screening values, "
          "not any ISO, RTO, utility or regional UFLS criteria.")


def _settings(args):
    import yaml

    from .settings import Settings
    data = {}
    if args.settings:
        with open(args.settings, encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
    s = Settings.from_dict(data)
    m, c = s.model, s.criteria
    for name, attr, obj in (("h39", "h39_mode", m), ("ibr_support", "ibr_support", m),
                            ("load_model", "load_model", m), ("gov_deadband", "gov_deadband_hz", m),
                            ("ibr_droop", "ibr_droop_pct", m), ("ibr_headroom", "ibr_headroom", m),
                            ("t_end", "t_end_s", m), ("ufls", "ufls_first_step_hz", c),
                            ("gov_headroom", "gov_headroom", m), ("load_damping", "load_damping", m),
                            ("ffr_mw", "ffr_mw", m), ("ffr_bus", "ffr_bus", m),
                            ("ffr_trigger", "ffr_trigger_hz", m), ("ffr_delay", "ffr_delay_s", m),
                            ("ffr_ramp", "ffr_ramp_s", m),
                            ("ffr_charge_mw", "ffr_charge_mw", m),
                            ("ffr_over_trigger", "ffr_over_trigger_hz", m),
                            ("storage_mw", "storage_mw", m), ("storage_charge_mw", "storage_charge_mw", m),
                            ("storage_bus", "storage_bus", m), ("storage_droop", "storage_droop_pct", m),
                            ("storage_deadband", "storage_deadband_hz", m),
                            ("battery_mwh", "battery_mwh", m), ("battery_soc", "battery_soc_pct", m),
                            ("battery_hold", "battery_hold_min", m),
                            ("v_peak_watch", "v_peak_watch_pu", c), ("v_peak_flag", "v_peak_flag_pu", c),
                            ("v_end_watch", "v_end_watch_pu", c), ("v_end_flag", "v_end_flag_pu", c),
                            ("overfreq", "overfreq_limit_hz", c)):
        val = getattr(args, name, None)
        if val is not None:
            setattr(obj, attr, val)
    return s.validate()


def _r(x):
    return round(x, 4) if isinstance(x, float) else x


#: Columns added since 0.4.0, after the 0.3.0 ones: (name, value from a record).
EXTRA_COLS = (
    ("frequency_result", lambda r: r["metrics"].get("freq_status")),
    ("voltage_result", lambda r: r["metrics"].get("voltage_status")),
    ("v_peak_pu", lambda r: r["metrics"].get("v_peak_pu")),
    ("v_peak_bus", lambda r: r["metrics"].get("v_peak_bus")),
    ("v_peak_time_s", lambda r: r["metrics"].get("t_v_peak_s")),
    ("v_peak_rise_pu", lambda r: r["metrics"].get("v_peak_rise_pu")),
    ("v_above_watch_s", lambda r: r["metrics"].get("v_above_watch_s")),
    ("v_end_max_pu", lambda r: r["metrics"].get("v_end_max_pu")),
    ("v_end_max_bus", lambda r: r["metrics"].get("v_end_max_bus")),
    ("v_end_rise_pu", lambda r: r["metrics"].get("v_end_rise_pu")),
    ("local_rocof_hz_s", lambda r: r["metrics"].get("rocof_local_hz_s")),
    ("local_rocof_bus", lambda r: r["metrics"].get("rocof_local_bus")),
    ("battery_result", lambda r: r["metrics"].get("battery_status")),
    ("battery_peak_mw", lambda r: (r.get("battery") or {}).get("peak_mw")),
    ("battery_end_mw", lambda r: (r.get("battery") or {}).get("end_mw")),
    ("battery_energy_run_mwh", lambda r: (r.get("battery") or {}).get("energy_run_mwh")),
    ("battery_can_hold_min", lambda r: (r.get("battery") or {}).get("can_hold_min")),
    # added in 0.4.1
    ("v_above_longest_s", lambda r: r["metrics"].get("v_above_longest_s")),
    ("v_above_longest_bus", lambda r: r["metrics"].get("v_above_longest_bus")),
)


def _write_csv(results, path):
    head = ["record", "event", "event_bus", "event_mw", "ibr_step", "ibr_share_pct", "ibr_units",
            "result", "nadir_or_zenith_hz", "time_to_extreme_s", "rocof_hz_s", "settling_hz",
            "settled", "margin_hz", "ek_mws", "power_step_mw", "sim_status", "notes"]
    head += [name for name, _ in EXTRA_COLS]
    recs = [("main", results["main"])] + [("unit_trip", r) for r in results["unit_trips"]]
    for sc in results["scans"]:
        recs += [(f"scan_{sc['kind']}", r) for r in sc["cells"]]
    recs += [(f"compare_{c['option']}", c["record"]) for c in results.get("compare") or []]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([f"Screening only - FreqResponse-Screen v{__version__}. Generic thresholds; see report."])
        w.writerow(head)
        for kind, r in recs:
            m = r["metrics"]
            w.writerow([_r(x) for x in [kind, r["event"]["kind"], r["event"]["bus"], r["event"]["mw"], r["step"],
                        r["ibr_share_pct"], " ".join(map(str, r["ibr_units"])), m["status"],
                        m["extreme_hz"], m["t_extreme_s"], m["rocof_hz_s"], m["settle_hz"],
                        m["settled"], m["margin_hz"], r["ek_mws"], r["dp_step_mw"],
                        r["status_sim"], " | ".join(m["reasons"])] + [get(r) for _, get in EXTRA_COLS]])


def cmd_run(args) -> int:
    from . import dashboard
    from .scenario import DEFAULT_IBR_ORDER, Event
    from .screen import LOAD_TRIP_SIZES, LOSS_SIZES, screen

    settings = _settings(args)
    if args.event == "gen_trip":
        event = Event("gen_trip", args.bus or 38)
    else:
        if args.mw is None:
            print("error: --mw is required for gen_loss and load_trip", file=sys.stderr)
            return 2
        event = Event(args.event, args.bus or (16 if args.event == "gen_loss" else 20), args.mw)
    order = tuple(int(x) for x in args.ibr_order.split(",")) if args.ibr_order else DEFAULT_IBR_ORDER

    def progress(i, n):
        if not args.quiet:
            print(f"\r  simulations: {i}/{n}", end="", file=sys.stderr, flush=True)

    if not args.quiet:
        print(f"FreqResponse-Screen v{__version__}: {event.label()}, IBR step {args.ibr_step}",
              file=sys.stderr)
    results = screen(settings, main_event=event, main_step=args.ibr_step, order=order,
                     compare=() if args.no_compare else (tuple(args.compare) if args.compare else None),
                     scans=not args.no_scan, jobs=args.jobs, progress=progress,
                     loss_sizes=tuple(args.loss_sizes) if args.loss_sizes else LOSS_SIZES,
                     trip_sizes=tuple(args.trip_sizes) if args.trip_sizes else LOAD_TRIP_SIZES)
    if not args.quiet:
        print(file=sys.stderr)
    out = args.out
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(dashboard.render(results))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(results, fh)
    if args.csv:
        _write_csv(results, args.csv)
    m = results["main"]["metrics"]
    if m["extreme_hz"] is None:
        print(f"{results['main']['event']['label']}: {m['status'].upper()} ({m['reasons'][0]})")
    else:
        print(f"{results['main']['event']['label']}: {m['status'].upper()} "
              f"(extreme {m['extreme_hz']:.3f} Hz, RoCoF {m['rocof_hz_s']:.3f} Hz/s, "
              f"margin {m['margin_hz']:+.3f} Hz)")
        print(f"  frequency {m['freq_status'].upper()}; voltage {m['voltage_status'].upper()} "
              f"(highest {m['v_peak_pu']:.3f} pu at bus {m['v_peak_bus']})"
              + (f"; battery hold time {m['battery_status'].upper()}" if m["battery_status"] else ""))
    print(f"Dashboard written to {os.path.abspath(out)}")
    return 0


def cmd_render(args) -> int:
    from . import dashboard
    try:
        with open(args.results, encoding="utf-8") as fh:
            results = json.load(fh)
    except FileNotFoundError:
        print(f"error: results file not found: {args.results}\n"
              "Save results with 'freqresponse-screen run --json results.json', "
              "then render that file.", file=sys.stderr)
        return 2
    except (json.JSONDecodeError, UnicodeDecodeError):
        print(f"error: {args.results} is not a FreqResponse-Screen JSON results file",
              file=sys.stderr)
        return 2
    if not isinstance(results, dict) or "main" not in results or "settings" not in results:
        print(f"error: {args.results} is not a FreqResponse-Screen JSON results file",
              file=sys.stderr)
        return 2
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(dashboard.render(results))
    print(f"Dashboard written to {os.path.abspath(args.out)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="freqresponse-screen", epilog=EPILOG,
                                description="Frequency response screening on the IEEE 39-bus case.")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="simulate and write the dashboard", epilog=EPILOG)
    r.add_argument("--event", choices=("gen_trip", "gen_loss", "load_trip"), default="gen_trip",
                   help="main event (default gen_trip)")
    r.add_argument("--bus", type=int, help="unit bus for gen_trip (30-38, default 38); "
                   "event bus for gen_loss (default 16) or load_trip (default 20)")
    r.add_argument("--mw", type=float, help="event size for gen_loss and load_trip, MW")
    r.add_argument("--ibr-step", type=int, default=0,
                   help="units replaced by IBRs for the main event and unit trips (0-9)")
    r.add_argument("--ibr-order", help="replacement order, e.g. 30,31,32,33,34,35,36,37,38")
    r.add_argument("--ibr-support", choices=("none", "droop"))
    r.add_argument("--ibr-droop", type=float, help="IBR droop, %% (default 5)")
    r.add_argument("--ibr-headroom", type=float, help="IBR upward headroom, fraction of rating (default 0.10)")
    r.add_argument("--h39", choices=("standalone", "as_published"), help="generator 39 inertia mode")
    r.add_argument("--load-model", choices=("constant_current", "constant_impedance"))
    r.add_argument("--gov-deadband", type=float, help="governor deadband, Hz (default 0)")
    r.add_argument("--gov-headroom", type=float,
                   help="governor headroom, fraction of rating above pre-event output (default: as published)")
    r.add_argument("--load-damping", type=float,
                   help="load frequency damping, %% load per %% frequency (default 0)")
    r.add_argument("--ffr-mw", type=float, help="fast frequency response battery size, MW (default 0 = off)")
    r.add_argument("--ffr-bus", type=int, help="FFR battery bus (default 16)")
    r.add_argument("--ffr-trigger", type=float, help="FFR trigger frequency, Hz (default 59.8)")
    r.add_argument("--ffr-delay", type=float, help="FFR start delay after the trigger, s (default 0.1)")
    r.add_argument("--ffr-ramp", type=float, help="FFR ramp to full output, s (default 0.15)")
    r.add_argument("--ffr-charge-mw", type=float,
                   help="two-way FFR: battery charging after over-frequency events, MW (default 0 = off)")
    r.add_argument("--ffr-over-trigger", type=float,
                   help="FFR over-frequency trigger, Hz (default 60.2)")
    r.add_argument("--storage-mw", type=float,
                   help="battery storage in droop mode, discharge limit, MW (default 0 = off)")
    r.add_argument("--storage-charge-mw", type=float,
                   help="storage charge limit, MW (default: same as --storage-mw)")
    r.add_argument("--storage-bus", type=int, help="storage bus (default 16)")
    r.add_argument("--storage-droop", type=float, help="storage droop, %% (default 5)")
    r.add_argument("--storage-deadband", type=float, help="storage deadband, Hz (default 0.036)")
    r.add_argument("--battery-mwh", type=float,
                   help="battery energy, MWh, shared by FFR and storage; turns on the energy and hold-time "
                        "check (default 0 = off)")
    r.add_argument("--battery-soc", type=float, help="battery state of charge at the event, %% (default 50)")
    r.add_argument("--battery-hold", type=float,
                   help="time the battery should hold its end-of-run power, minutes (default 15, generic)")
    r.add_argument("--compare", nargs="+", choices=("none", "ibr_droop", "ffr", "storage", "ffr_storage"),
                   metavar="OPTION", help="support options compared for the main event, 2 to 4 of: none, "
                   "ibr_droop, ffr, storage, ffr_storage (default: four of them)")
    r.add_argument("--no-compare", action="store_true", help="skip the comparison of support options")
    r.add_argument("--v-peak-watch", type=float, help="peak bus voltage, watch, pu (default 1.10)")
    r.add_argument("--v-peak-flag", type=float, help="peak bus voltage, flag, pu (default 1.20)")
    r.add_argument("--v-end-watch", type=float, help="bus voltage at the end of the run, watch, pu (default 1.05)")
    r.add_argument("--v-end-flag", type=float, help="bus voltage at the end of the run, flag, pu (default 1.10)")
    r.add_argument("--ufls", type=float, help="first UFLS step, Hz (default 59.5)")
    r.add_argument("--overfreq", type=float, help="over-frequency limit, Hz (default 60.5)")
    r.add_argument("--t-end", type=float, help="simulated time, s (default 20)")
    r.add_argument("--settings", help="YAML file with 'criteria' and 'model' sections")
    r.add_argument("--no-scan", action="store_true", help="skip the two heat-map scans")
    r.add_argument("--loss-sizes", type=float, nargs="+", help="generation-loss scan sizes, MW")
    r.add_argument("--trip-sizes", type=float, nargs="+", help="load-trip scan sizes, MW")
    r.add_argument("--jobs", type=int, default=1,
                   help="parallel simulations (default 1). Each uses about 0.3-0.5 GB of memory; "
                        "about half your processor count is a good start")
    r.add_argument("--out", default="freqresponse_report.html", help="dashboard file")
    r.add_argument("--json", help="also save all results as JSON")
    r.add_argument("--csv", help="also save all results as CSV")
    r.add_argument("--quiet", action="store_true")
    r.set_defaults(func=cmd_run)

    d = sub.add_parser("render", help="rebuild the dashboard from a saved JSON result")
    d.add_argument("results")
    d.add_argument("--out", default="freqresponse_report.html")
    d.set_defaults(func=cmd_render)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ValueError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
