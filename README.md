# snow-field-data

Tools and data for estimating how long snow covers the ground at an alpine
snow-field site, and how long the ground is exposed, using buried
temperature loggers.

The main tool is `snow_cover.py`. It reads daily ground-temperature summaries
exported from Onset HOBO loggers. It classifies each day as snow-covered or
exposed and reports the start, end and length of each cover season and each
snow-free period.

## Why ground temperature works

The sensors sit about 6 cm below the surface. When the ground is bare, the
sensor follows the daily cycle of sun and air, and the daily range
(max − min) is typically 5–18 °C. A few centimetres of snow insulates the
ground. The daily cycle all but disappears (a range of about 0.00–0.03 °C),
and the ground settles close to 0 °C, rarely much below it.

The daily range is the clearest signal. In autumn the ground is often still
at +0.5 to +1.5 °C when the daily cycle collapses under new snow, so a test
on temperature alone would date the start of cover too late. That is why
the program combines both tests.

## Definitions

| Term | Definition | Option (default) |
|---|---|---|
| Covered day | Daily range < *R* **and** \|daily average\| ≤ *A* | `--max-range` (0.5 °C), `--max-abs-avg` (2.0 °C) |
| Exposed day | Any other day that has data | |
| Cover season | Starts with the first run of ≥ *N* consecutive covered days. Ends at the last covered day before a run of ≥ *N* exposed or missing days. Shorter exposed breaks inside a season are listed but do not end it. | `--min-days` (7) |
| Exposed period | The time between cover seasons | |
| Short episode | A run of covered days outside any cover season, such as early snow that melts within a few days. Listed separately and counted in the covered-day total. | |
| Truncated | A period that touches the start or end of the record. Its true length is at least the number shown. | |

## Requirements

Python 3.6 or newer. The program uses only the standard library, so there is
nothing to install. It runs on Linux, macOS and Windows.

## Usage

```sh
python3 snow_cover.py FILE.csv [FILE2.csv ...] \
    [--max-range 0.5] [--max-abs-avg 2.0] [--min-days 7] \
    [--summary-csv periods.csv] [--daily-csv days.csv]
```

| Option | Meaning |
|---|---|
| `--max-range C` | Largest daily range (°C) that still counts as covered |
| `--max-abs-avg C` | Largest \|daily average\| (°C) that still counts as covered |
| `--min-days N` | Consecutive days needed to start or end a cover season |
| `--summary-csv FILE` | Write the table of periods for all input files to a CSV |
| `--daily-csv FILE` | Write each day's values and classification for all input files to a CSV, useful for plotting and checking the definitions |

Several files can be given at once. Each file gets its own report, and the
CSV outputs combine all files, with a `file` column to tell them apart. The
program exits with status 1 if any file could not be read.

## Input format

The input is a HOBOware CSV export of a logger set to record daily
statistics:

```
"Plot Title: 20126712"
"#","Date Time, GMT-06:00","Max: Temperature, °C","Min: Temperature, °C","Avg: Temperature, °C","Coupler Detached",...
1,14/09/24 00:00:00,14.888,8.020,11.485,,,,,,
2,14/09/24 16:00:00,,,,Logged,,,,,
3,15/09/24 00:00:00,13.594,5.385,8.791,,,,,,
```

- Dates are `DD/MM/YY HH:MM:SS`.
- A record stamped day *D* at 00:00:00 summarises the 24 hours of day *D* − 1.
  The program reports days, not stamps, so the record above dated
  14/09/24 appears as 2024-09-13.
- Rows with empty temperature cells are logger events (Coupler Detached,
  Bad Battery, Host Connected, and so on) and are skipped.
- Columns are found by their header names. If the Max/Min/Avg columns
  appear twice, as in some exports, the first set is used.
- Temperatures in °F are converted to °C.
- The file can have a UTF-8 byte-order mark and Windows (CRLF) line endings.
- The program warns about, and skips, data rows not stamped at 00:00:00 and
  duplicate days. Days with no record are counted as missing.

Dates are reported on the logger's own clock. The time zone printed in the
report is copied from the file's header, and no conversion is done.

## Output

For each file, a report like this one (from the data in this repository):

```
==============================================================================
File:   Hobo_data_12.03.26/201267128muphillfromsnowfieldcenter82326_0.csv
Record: 2024-09-13 to 2026-08-24 (711 days; times on logger clock, header says GMT-06:00)
Rule:   covered if range < 0.5 C and |avg| <= 2 C; seasons need >= 7 days

Period   First day  Last day     Days  Covered  Exposed  Missing  Note
exposed  2024-09-13 2024-10-30     48        0       48        0  TRUNCATED (lower bound)
covered  2024-10-31 2025-07-22    265      265        0        0  
exposed  2025-07-23 2025-10-11     81        1       80        0  
covered  2025-10-12 2026-07-26    288      288        0        0  
exposed  2026-07-27 2026-08-24     29        0       29        0  TRUNCATED (lower bound)

Short covered episodes outside cover seasons (< 7 days):
  2025-10-04 to 2025-10-04  (1 day)

Totals over record: 554 covered days, 157 exposed days, 0 missing
Complete covered periods: 265, 288 days (mean 276.5)
Complete exposed periods: 81 days (mean 81.0)
```

`Days` is the calendar length of the period. `Covered`, `Exposed` and
`Missing` count the days of each kind inside it. For example, the 2025
exposed period contains the one-day short episode.

**`--summary-csv` columns:** `file`, `period` (`covered` or `exposed`),
`first_day`, `last_day`, `days`, `covered_days`, `exposed_days`,
`missing_days`, `truncated` (`True` or `False`).

**`--daily-csv` columns:** `file`, `day`, `tmax`, `tmin`, `tavg`, `range`,
`day_state` (that day's own classification: `covered`, `exposed` or
`missing`), `period` (the cover season or exposed period the day belongs to).

## Results for the included data

Sensor 20126712, uphill from the snow-field centre, 13 Sep 2024 – 24 Aug 2026:

- Snow cover lasted **265 days** in 2024–25 and **288 days** in 2025–26.
- The one complete snow-free period lasted **81 days**, from 23 Jul to
  11 Oct 2025.

**Sensitivity.** Melt-out is sharp: the daily range jumps from about 0 to
about 10 °C in a single day, so the melt-out dates do not depend on the
settings. Onset is gradual, so the start date does:

| Setting | 2025–26 onset | Cover (days) | Snow-free 2025 (days) |
|---|---|---|---|
| defaults | 2025-10-12 | 288 | 81 |
| `--max-abs-avg 1.0` | 2025-10-15 | 285 | 84 |
| `--max-range 0.1` | 2025-10-19 | 281 | 88 |

The 2024–25 onset moves only from 31 Oct to 1 Nov across these settings.

## Caveats

- **Time zone.** The file header says GMT-06:00. Which clock the logger was
  actually set to is not confirmed. Durations are unaffected, but reported
  dates could be off by a day.
- **Shallow snow.** The method detects snow deep enough to damp the daily
  cycle at 6 cm depth. A thin dusting may not register, and the onset date
  is the least certain part of the result.
- **Not snow depth.** The program says whether the ground is covered, not
  how much snow there is.
- **Logger events.** The included record has a "Bad Battery" event on
  7 Jun 2026. The data after it looks normal, but check any record with such
  events.

## License and citation

The software and the data are covered by different terms:

- **Software** (`snow_cover.py`): BSD 3-Clause License, copyright James
  Gallagher. See [`LICENSE`](LICENSE).
- **Data** (everything in `Hobo_data_*/`, including files derived from it):
  see [`DATA_LICENSE`](DATA_LICENSE). In short, before using the data for
  anything beyond viewing it, email the data owner at
  [mapple@mtech.edu](mailto:mapple@mtech.edu), and cite the data in any work
  that uses it. Depositing the data elsewhere needs written permission.

To cite the software or the data, use GitHub's "Cite this repository"
button or the details in [`CITATION.cff`](CITATION.cff).

## Repository layout

```
snow_cover.py                    the analysis program (BSD-3-Clause)
LICENSE                          software license
DATA_LICENSE                     terms for using the data
CITATION.cff                     how to cite this repository
Hobo_data_12.03.26/              HOBO data files (see DATA_LICENSE)
  201267128muphillfromsnowfieldcenter82326_0.csv              HOBO export (Max/Min/Avg)
  201267128muphillfromsnowfieldcenter82326.csv                same data, temperature columns repeated
  201267128muphillfromsnowfieldcenter82326_daily_coverage.csv per-day output from --daily-csv
```
