---
name: rainmap-br
description: Make a rainfall forecast map for Brazil (whole country or one state, all areas or soybean areas, 1 to 16 days). Use when a user asks where and how much it will rain in the next days in Brazilian crop regions. Runs one command and checks one file.
---

# rainmap-br: instructions for an agent

Use one command. Do not read or edit the source code. Do not invent options.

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
| no date, or "now" | `--cycle` | latest |
| a past date | `--cycle` | YYYY-MM-DDTHH in UTC, hour 00, 06, 12 or 18 |

## Step 3. Run

```
uv run rainmap run --region MT --crop all --days 7 --cycle latest
```

## Step 4. Check the result

The run is good only if all four are true:
1. The exit code is 0.
2. The last line starts with `OK `.
3. The file `manifest.json` has `"status": "ok"`.
4. `stats.share_with_data` is above 0.5 for `--crop all`.

If one check fails, say so. Do not say the map is good.

## Step 5. Report

Give these facts from `manifest.json`, with the numbers as written:
- `params.cycle` (the forecast run, UTC) and the period it covers
- `stats.mm_mean`, `stats.mm_p95`, `stats.mm_max` (millimetres over the whole period)
- the path of the PNG

## If the command fails

| Exit code | Meaning | Action |
|---|---|---|
| 2 | A parameter is wrong | Read the `Fix:` line. Change that field. Run again once. |
| 3 | The forecast is not on the server | Run again with `--cycle latest`. If it fails again, tell the user. |
| 4 | A data file is missing | Tell the user the file name. Do not make the file. |

## Rules

- Never pick a date from memory. Use `--cycle latest` or a date the user gave.
- Never round numbers from the manifest.
- `--crop soy` needs `data/masks/soy.tif`. If it is missing (exit 4), offer `--crop all` and say that it shows all areas.
- GFS is a model forecast. Say "forecast", not "it will rain".
