#!/usr/bin/env python3
# SPDX-License-Identifier: BSD-3-Clause
# Copyright (c) 2026 James Gallagher
"""
snow_cover.py - estimate snow-covered and snow-free (exposed) periods from
HOBO daily ground-temperature summaries (Max / Min / Avg per 24 h).

Input format (HOBOware CSV export):
  line 1   "Plot Title: ..."
  line 2   header: "#","Date Time, GMT-06:00","Max: Temperature, °C","Min: ...","Avg: ...",<event columns>
  rows     n,DD/MM/YY HH:MM:SS,max,min,avg,...
A row stamped D 00:00:00 summarises the 24 h of day D-1.  Rows with empty
temperature cells (logger events: Coupler Detached, Bad Battery, ...) are
ignored.  If the temperature columns appear more than once, the first set
is used.  Temperatures in °F are converted to °C.

Definitions (all thresholds are command-line options):
  covered day   daily range (max - min) < --max-range  (default 0.5 °C)
                AND |daily avg| <= --max-abs-avg        (default 2.0 °C)
                Snow insulates the sensor (~6 cm deep), so the daily cycle
                collapses and the ground sits near 0 °C.
  exposed day   any other day with data.
  cover season  starts with the first run of >= --min-days consecutive
                covered days and ends at the last covered day before a run
                of >= --min-days exposed (or missing) days.  Shorter
                exposed breaks inside a season are listed but do not end it.
  exposed period the time between cover seasons.
  short episode a run of covered days outside any cover season (e.g. early
                transient snow).  Listed separately and included in the
                total covered-day count.
Periods touching the start or end of the record are flagged TRUNCATED: their
true length is at least the number shown.

Dates are reported on the logger's clock (the time zone named in the file
header); no time-zone conversion is applied.

Usage:
  python3 snow_cover.py FILE.csv [FILE2.csv ...] [--max-range 0.5]
         [--max-abs-avg 2.0] [--min-days 7] [--daily-csv OUT.csv]
         [--summary-csv OUT.csv]
"""
import argparse
import csv
import datetime as dt
import os
import re
import sys

ONE_DAY = dt.timedelta(days=1)


def read_hobo(path):
    """Return (tz_label, {date: (tmax, tmin, tavg)}, [warnings])."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    hdr_i = next((i for i, r in enumerate(rows) if r and r[0].strip() == "#"), None)
    if hdr_i is None:
        raise ValueError("no '#' header row found")
    hdr = rows[hdr_i]

    def col(prefix):
        for i, h in enumerate(hdr):
            if h.strip().startswith(prefix):
                return i
        raise ValueError("no column starting with '%s'" % prefix)

    i_dt, i_max, i_min, i_avg = col("Date Time"), col("Max:"), col("Min:"), col("Avg:")
    m = re.search(r"(GMT\s*[+-]\d\d:\d\d|UTC)", hdr[i_dt])
    tz = m.group(1) if m else "not stated"
    fahr = "F" in hdr[i_max].split(",")[-1]

    days, warnings = {}, []
    need = max(i_dt, i_max, i_min, i_avg)
    for r in rows[hdr_i + 1:]:
        if len(r) <= need:
            continue
        try:
            vals = [float(r[i]) for i in (i_max, i_min, i_avg)]
        except ValueError:
            continue  # event row, no temperatures
        stamp = dt.datetime.strptime(r[i_dt].strip(), "%d/%m/%y %H:%M:%S")
        if stamp.time() != dt.time(0, 0, 0):
            warnings.append("skipped data row not at 00:00:00: %s" % r[i_dt])
            continue
        if fahr:
            vals = [(v - 32.0) * 5.0 / 9.0 for v in vals]
        day = stamp.date() - ONE_DAY  # summary at D 00:00 covers day D-1
        if day in days:
            warnings.append("duplicate record for %s; keeping the last" % day)
        days[day] = tuple(vals)
    if not days:
        raise ValueError("no temperature records found")
    return tz, days, warnings


def classify(days, max_range, max_abs_avg):
    """List of (date, state, values) for every calendar day; state C/E/M."""
    first, last = min(days), max(days)
    out = []
    d = first
    while d <= last:
        v = days.get(d)
        if v is None:
            s = "M"
        else:
            tmax, tmin, tavg = v
            s = "C" if (tmax - tmin) < max_range and abs(tavg) <= max_abs_avg else "E"
        out.append((d, s, v))
        d += ONE_DAY
    return out


def runs_of(states):
    """[(state, start_index, end_index)] for consecutive equal states."""
    runs, start = [], 0
    for i in range(1, len(states) + 1):
        if i == len(states) or states[i] != states[start]:
            runs.append((states[start], start, i - 1))
            start = i
    return runs


def find_periods(states, min_days):
    runs = runs_of(states)
    n = len(states)
    seasons = []
    for s, a, b in runs:
        if s != "C" or b - a + 1 < min_days:
            continue
        if seasons:
            pb = seasons[-1][1]
            long_break = any(rs != "C" and rb - ra + 1 >= min_days
                             for rs, ra, rb in runs if ra > pb and rb < a)
            if not long_break:
                seasons[-1] = (seasons[-1][0], b)
                continue
        seasons.append((a, b))

    periods = []  # (kind, start_idx, end_idx)
    pos = 0
    for a, b in seasons:
        if a > pos:
            periods.append(("exposed", pos, a - 1))
        periods.append(("covered", a, b))
        pos = b + 1
    if pos < n:
        periods.append(("exposed", pos, n - 1))

    def inside(a, b):
        return any(sa <= a and b <= sb for sa, sb in seasons)

    short = [(a, b) for s, a, b in runs if s == "C" and not inside(a, b)]
    breaks = [(a, b) for s, a, b in runs if s == "E" and inside(a, b)]
    return periods, short, breaks


def analyse(path, args):
    tz, days, warnings = read_hobo(path)
    daily = classify(days, args.max_range, args.max_abs_avg)
    states = [s for _, s, _ in daily]
    periods, short, breaks = find_periods(states, args.min_days)
    n = len(daily)
    date = lambda i: daily[i][0]

    print("=" * 78)
    print("File:   %s" % path)
    print("Record: %s to %s (%d days; times on logger clock, header says %s)"
          % (date(0), date(n - 1), n, tz))
    print("Rule:   covered if range < %.3g C and |avg| <= %.3g C; seasons need >= %d days"
          % (args.max_range, args.max_abs_avg, args.min_days))
    for w in warnings:
        print("Warning: %s" % w)
    miss = states.count("M")
    if miss:
        print("Warning: %d day(s) with no data" % miss)
    print()
    print("%-8s %-10s %-10s %6s %8s %8s %8s  %s"
          % ("Period", "First day", "Last day", "Days", "Covered", "Exposed", "Missing", "Note"))
    summary = []
    for kind, a, b in periods:
        seg = states[a:b + 1]
        trunc = a == 0 or b == n - 1
        row = dict(file=os.path.basename(path), period=kind, first_day=date(a),
                   last_day=date(b), days=b - a + 1, covered_days=seg.count("C"),
                   exposed_days=seg.count("E"), missing_days=seg.count("M"),
                   truncated=trunc)
        summary.append(row)
        print("%-8s %-10s %-10s %6d %8d %8d %8d  %s"
              % (kind, row["first_day"], row["last_day"], row["days"], row["covered_days"],
                 row["exposed_days"], row["missing_days"],
                 "TRUNCATED (lower bound)" if trunc else ""))

    print()
    if short:
        print("Short covered episodes outside cover seasons (< %d days):" % args.min_days)
        for a, b in short:
            print("  %s to %s  (%d day%s)" % (date(a), date(b), b - a + 1, "" if a == b else "s"))
    else:
        print("Short covered episodes outside cover seasons: none")
    if breaks:
        print("Short exposed breaks inside cover seasons:")
        for a, b in breaks:
            print("  %s to %s  (%d day%s)" % (date(a), date(b), b - a + 1, "" if a == b else "s"))
    print()
    print("Totals over record: %d covered days, %d exposed days, %d missing"
          % (states.count("C"), states.count("E"), miss))
    full = [r for r in summary if not r["truncated"]]
    for kind in ("covered", "exposed"):
        lens = [r["days"] for r in full if r["period"] == kind]
        if lens:
            print("Complete %s periods: %s days (mean %.1f)"
                  % (kind, ", ".join(map(str, lens)), sum(lens) / float(len(lens))))
    print()

    if args.daily_csv:
        label = {}
        for kind, a, b in periods:
            for i in range(a, b + 1):
                label[i] = kind
        with open(args.daily_csv, "a" if args._daily_started else "w", newline="") as fh:
            w = csv.writer(fh)
            if not args._daily_started:
                w.writerow(["file", "day", "tmax", "tmin", "tavg", "range", "day_state", "period"])
                args._daily_started = True
            names = {"C": "covered", "E": "exposed", "M": "missing"}
            for i, (d, s, v) in enumerate(daily):
                vals = ["%.3f" % x for x in v] + ["%.3f" % (v[0] - v[1])] if v else ["", "", "", ""]
                w.writerow([os.path.basename(path), d] + vals + [names[s], label[i]])
    return summary


def main():
    p = argparse.ArgumentParser(description="Snow-cover durations from HOBO daily ground temperatures.")
    p.add_argument("files", nargs="+", help="HOBO CSV export(s)")
    p.add_argument("--max-range", type=float, default=0.5,
                   help="max daily (max-min) range for a covered day, C (default 0.5)")
    p.add_argument("--max-abs-avg", type=float, default=2.0,
                   help="max |daily average| for a covered day, C (default 2.0)")
    p.add_argument("--min-days", type=int, default=7,
                   help="consecutive days needed to start or end a cover season (default 7)")
    p.add_argument("--daily-csv", help="write per-day classification to this CSV")
    p.add_argument("--summary-csv", help="write the period table to this CSV")
    args = p.parse_args()
    args._daily_started = False

    all_rows, status = [], 0
    for f in args.files:
        try:
            all_rows += analyse(f, args)
        except (OSError, ValueError) as e:
            print("Error: %s: %s" % (f, e), file=sys.stderr)
            status = 1
    if args.summary_csv and all_rows:
        with open(args.summary_csv, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(all_rows[0].keys()))
            w.writeheader()
            w.writerows(all_rows)
    return status


if __name__ == "__main__":
    sys.exit(main())
