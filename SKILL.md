---
name: rainmap-br
description: Make a rainfall forecast map for Brazil (whole country or one state, all areas or soybean areas, 1 to 16 days). Use when a user asks where and how much it will rain in the next days in Brazilian crop regions. Runs one command and checks one file.
---

# rainmap-br: instructions for an agent

Use one command. Do not read or edit the source code. Do not invent options.

## Step 0. Check the install (offline, 5 seconds)

```
uv run rainmap verify
```

The last line must be `VERIFY OK`. If it is not, stop and tell the user.

## Step 1. Read the allowed values

```
uv run rainmap schema
```

Use only values from this output.

## Step 2. Map the request to three fields

| User says | Field | Value |
|---|---|---|
| a state name or "Brazil" | `--region` | state code (for example MT) or BR |
| "soy", "soybean areas" | `--crop` | soy |
| no crop, or "everything" | `--crop` | all |
| "next N days", "next week" = 7 | `--days` | integer 1 to 16 |
| "anomaly", "vs normal", "above or below average" | `--map` | anomaly |
| anomaly in millimetres | `--scale` | mm (default is percent) |
| anomaly against observed rain, long record | `--normal` | obs (default gfs). Needs the local file from `tools/build_obs_normal.py`. If exit 4, report it and do not switch to gfs without saying so |
| no date, or "now" | `--cycle` | latest |
| a past date | `--cycle` | YYYY-MM-DDTHH in UTC, hour 00, 06, 12 or 18 |

## Step 3. Run

```
uv run rainmap run --region MT --crop all --days 7 --cycle latest
```

## Step 4. Check the result

The run is good only if all five are true:
1. The exit code is 0.
2. The last line starts with `OK `.
3. The file `manifest.json` has `deterministic.status` equal to `ok` or `ok_with_warnings`.
4. `deterministic.warnings` is empty. If it is not empty, you must tell the user every warning, word for word.
5. `stats.share_with_data` is above 0.5 for `--crop all`.

If one check fails, say so. Do not say the map is good.

## Step 5. Report

Give these facts from `manifest.json`, with the numbers as written:
- `params.cycle` (the forecast run, UTC) and the period it covers
- `stats.mm_mean`, `stats.mm_p95`, `stats.mm_max` (millimetres over the whole period)
- `deterministic.source.id` (which source supplied the forecast: aws or nomads)
- for `--map anomaly`: `baseline.years`, `baseline.n_samples`, `baseline.caveat`, and `stats.forecast_mm_mean`, `stats.normal_mm_mean`, `stats.anomaly_of_means_pct`
- every item in `deterministic.warnings`, or the words "no warnings"
- the path of the PNG

## If the command fails

| Exit code | Meaning | Action |
|---|---|---|
| 1 | A bug in the tool | Tell the user the full error line. Do not try to fix the code. |
| 2 | A parameter is wrong | Read the `Fix:` line. Change that field. Run again once. |
| 3 | The forecast is not on any server | The tool already tried aws and nomads. Run again with `--cycle latest`. If it fails again, tell the user both causes from the error line. |
| 4 | A data file is missing | Tell the user the file name. Do not make the file. |
| 5 | `rainmap verify` failed | Tell the user which check failed. Do not run maps until it is fixed. |

## Rules

- Do not use `--source` unless the user asks. The default tries aws, then nomads.
- For anomaly maps you must say which normal was used. `gfs`: mean of past GFS forecasts, about 5 years, not a 30-year climate normal. `obs`: observed rain (MERGE), 25 years, GFS bias not removed.
- Never pick a date from memory. Use `--cycle latest` or a date the user gave.
- Never round numbers from the manifest.
- `--crop soy` needs the file `src/rainmap/data/masks/soy.tif`. If it is missing (exit 4), offer `--crop all` and say that it shows all areas.
- Say that the soy mask has cells of about 9 km, and that the forecast cells are about 28 km.
- GFS is a model forecast. Say "forecast", not "it will rain".
