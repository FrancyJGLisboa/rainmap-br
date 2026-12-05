# rainmap-br

Rainfall **forecast** maps for Brazilian crop areas, from the NOAA GFS model.
One command. Same inputs give the same numbers. No Earth Engine and no account at run time.

Mapas de **previsão** de chuva para áreas agrícolas do Brasil, a partir do modelo GFS da NOAA.
Um comando. Mesma entrada, mesmos números. Sem Earth Engine e sem conta no uso diário.

## Quick start

```bash
git clone https://github.com/FrancyJGLisboa/rainmap-br && cd rainmap-br
uv sync --frozen                                           # exact versions from uv.lock
uv run rainmap verify                                      # offline proof, no network: prints VERIFY OK
uv run rainmap run --region MT --crop soy --days 7         # latest forecast, Mato Grosso, soy areas, 7 days
uv run rainmap schema                                      # every allowed value, as JSON
uv run pytest                                              # tests; the network is blocked while they run
```

Anomaly map (forecast against the normal):

```bash
uv run rainmap run --region MT --crop soy --days 7 --map anomaly                 # percent, default
uv run rainmap run --region MT --crop soy --days 7 --map anomaly --scale mm      # millimetres
uv run rainmap run --region MT --crop soy --days 7 --map anomaly --normal obs     # normal from observed rain, 2001-2025 (MERGE)
```

The first anomaly run downloads about 75 past GFS records (about 55 MB, 30 s). Later runs reuse the cache (`.cache/`, about 9 s).

Output (folder `outputs/MT_soy_7d_<cycle>/`, or `outputs/anomaly-percent_MT_soy_7d_<cycle>/`):
- `*.png` the map
- `*.tif` the same data, GeoTIFF (EPSG:4326, mm)
- `manifest.json` the proof of what ran (see below)

## How it works

```
NOAA GFS 0.25 deg (AWS Open Data, one 0.4 MB record by HTTP range)
   -> bilinear regrid to the crop-mask grid
   -> clip to the state polygon (IBGE) and to the crop mask
   -> PNG + GeoTIFF + manifest.json
```

| Piece | Where it comes from | Needed at run time |
|---|---|---|
| Forecast | NOAA GFS on AWS Open Data | yes (network) |
| State borders | `src/rainmap/data/boundaries/br_uf.geojson` (IBGE, in the package) | no network |
| Crop mask | `src/rainmap/data/masks/soy.tif` (IFPRI SPAM 2020, in the package) | no network |

## What proves a run (and what does not)

Every run writes `manifest.json`. Read these fields before you trust a map:

| Field | Meaning |
|---|---|
| `deterministic.status` | `ok` or `ok_with_warnings`. Read `warnings` when it is the second. |
| `deterministic.warnings` | Every gap the code found. Example: cells of the region that lie outside the crop mask. Empty means none found. |
| `deterministic.source` | Which source ran (`id`), the exact URL, the data record, the SHA-256 of the forecast bytes, and `failed_attempts` (sources that failed first, with the cause). |
| `deterministic.assets` | SHA-256 of the borders file and the mask file. |
| `deterministic.stats` | `cells_with_data` = cells that have a value. `share_with_data` = that number divided by all cells of the region. For `--crop soy` it is below 1 on purpose: it is the share of cells that are soy. |
| `environment` | Python, package versions, platform, git commit. Differs between machines. Not part of the comparison. |

**Same input, same result.** Two runs with the same `--cycle` give the same `deterministic` block and the same GeoTIFF bytes.
The PNG may differ in a few bytes between machines (font and library versions). Compare the GeoTIFF or the manifest, not the PNG.
The two sources gave the same numbers: on 2026-12-05 (cycle 06z, MT, soy, 7 days) the GeoTIFF values were identical (largest difference 0.0 mm) and the forecast bytes had the same SHA-256. This is one check, not a guarantee for every cycle.
A new GFS cycle gives a new map. Pass `--cycle YYYY-MM-DDTHH` to repeat an old one.

**Checks the code does for you (it stops or warns, never fills in):**
- A bad parameter stops the run with a `Fix:` line (exit 2).
- The GRIB message must be total precipitation, in kg/m2 (= mm), with the step range you asked for. Else exit 3.
- The forecast grid must cover the whole region. Else exit 3.
- A damaged cache file is deleted and downloaded again.
- If AWS fails, NOMADS runs. The run then has `ok_with_warnings` and a `source_fallback` warning that names the cause. `--source aws` or `--source nomads` forces one source.
- A network error is reported as a network error. Only HTTP 403 or 404 means "this cycle is not there".
- NOMADS sends two precipitation records (the last 6 hours and the total). The code picks the total by its step range, not by position.
- Crop-mask cells with no data count as "not crop". Region cells outside the mask file get no value and appear in `warnings`.
- Any other error gives exit 1 with a message. It never gives a silent success.

`uv run rainmap verify` checks, with no network, that the data files have the expected SHA-256 and that a real GFS file still gives the golden numbers (`src/rainmap/data/fixtures/golden.json`).

Exit codes: 0 ok (still read the manifest status), 1 unexpected error, 2 bad parameter, 3 data not available, 4 data file missing, 5 verify failed.

Want the same tool for another country? Use the prompt in [docs/BUILD_PROMPT.md](docs/BUILD_PROMPT.md).

## Anomaly maps: what the "normal" is, and how far to trust it

**The normal** is the mean of past GFS forecasts, not observed rain. For each past year (2021 onward, GFS v16 archive on AWS),
the code takes the 00z cycles of the same calendar day plus or minus 7 days (15 per year), and averages the same 0-N hour total.
The year of the forecast is never used. Fewer than 30 readable cycles stops the run.

**Why the model's own forecasts:** GFS is wetter or drier than the real world. If the forecast and the normal both come from GFS,
that bias is in both numbers and cancels in the difference. This is an argument, and the check below shows how big the bias is.

**Percent anomaly** is blank where the normal is below 0.5 mm per day (the dry season). The run says how many cells, in `warnings`.
Use `--scale mm` there.

**What the map and the manifest always say:** the years used, the number of samples, any cycle that was left out and why
(`baseline.absent_dates`, `baseline.corrupt_dates`), and the caveat "short record, not a 30-year normal".

**Independent check (measured once, 2026-12-05; MT, soy cells, 7 days, 74 cycles; `tools/check_baseline_vs_merge.py`).**
Observed rain is the CPTEC/INPE MERGE daily analysis, for the same dates and the same cells. The 12 hour offset between a GFS day
and a MERGE day is a known approximation.

| | mm in 7 days | note |
|---|---|---|
| GFS normal (used by rainmap) | 50.0 | |
| Observed (MERGE) | 39.4 | GFS is 1.27 times the observed value |
| Forecast of 2026-12-05 06z | 33.6 | |
| Anomaly against the GFS normal | -32.8% | what the map shows |
| Anomaly against the observed normal | -14.6% | for comparison |

Both say "drier than normal". They disagree on how much. The spatial pattern of the GFS normal also differs from the observed one
(correlation 0.30 across the 6,951 soy cells). Read the colours as "drier or wetter than GFS usually forecasts for this time of year",
not as "this percent below the true climate". This is one region and one date. It is not a guarantee for other regions or seasons.

**Cycles with a damaged file:** the AWS archive file for 2022-11-30 00z has an index that does not match its data
(the bytes at the indexed position are not a GRIB message). The code leaves that cycle out and says so. It does not stop the run.

## Crop mask (soy)

The mask is in the package (built from IFPRI SPAM 2020, see `DATA_SOURCES.md` for the citation).
To rebuild it, or to make a mask for another crop or country, use one of two ways, no Earth Engine.
After you change a data file, run `python tools/write_checksums.py` and say why in the commit.

**A. SPAM table** (about 9 km cells, any country in the table):

```bash
uv run python tools/build_mask_spam.py --table crop_mask_selected.zip --column SOYB_A --country Brazil --out src/rainmap/data/masks/soy.tif
```

The table is the IFPRI SPAM 2020 harvested-area data (average 2019-2021): <https://doi.org/10.7910/DVN/SWPENT>.
Cite IFPRI as the source if you share a mask made from it (see `DATA_SOURCES.md`).

**B. MapBiomas GeoTIFF** (finer, Brazil only):

```bash
uv run python tools/build_mask.py --mapbiomas brasil_coverage_2023.tif --crop soy --out src/rainmap/data/masks/soy.tif
```

Download the GeoTIFF from <https://brasil.mapbiomas.org/en/colecoes-mapbiomas/>. This route is tested only with synthetic data.

Method A reads harvested area. It is not a land-cover map, so it shows where soy is grown, not exact field edges.

## Reproducible, also for LLM agents

- The code decides. `SKILL.md` is the full instruction for an agent: one command, one checklist.
- `tests/test_golden.py` keeps a real GFS file and its expected numbers. If the calculation changes, the test fails.
- `tests/test_failures_are_visible.py` checks that each known failure stops the run or shows in the manifest.

## Not done yet (read this before you depend on it)

- **Two forecast sources, same model.** AWS first, then NOMADS. Both carry NOAA GFS. If both are down you get exit 3 with both causes. NOMADS keeps only about 10 days, so an old `--cycle` works on AWS only.
- **The default anomaly normal is short** (about 5 years, from 2021-03-23) and comes from GFS itself. Use `--normal obs` for 25 years of observed rain.
- **`--normal obs` file is in the repository** (14 MB). The owner confirmed with INPE that this use is allowed. You can rebuild it with `tools/build_obs_normal.py` (about 30 minutes).
- **`--normal obs` keeps the GFS bias.** Observed rain has no GFS bias, so a forecast with a wet bias looks wetter than normal. Check measured once (MT soy, 7 days, 2026-12-05): GFS normal 50.0 mm, observed normal 48.1 mm, forecast 33.6 mm. Anomaly -33% (GFS normal) and -30% (observed normal).
- **Observed normal checked against a second source** (NOAA CPC gauges, MT soy, 7 days, 2016-2025, one date, one region): MERGE 44.2 mm, CPC 45.0 mm, ratio 0.98, spatial correlation 0.69. Run `tools/check_obs_normal_vs_cpc.py` to repeat.
- **The anomaly needs the AWS archive.** NOMADS keeps only about 10 days, so it cannot make the normal. If AWS is down and the cache is empty, the anomaly run stops with exit 3.
- **Only soy has a mask.** `--crop all` shows every area.
- **The mask is coarse** (about 9 km). The forecast is coarser still (about 28 km). Neither shows a single farm.
- The SPAM table version (V1 or V2) used for the mask was not verified. See `DATA_SOURCES.md`.
- The forecast is a model result. It is not a measurement of rain that fell.

## Data sources and credits

- Forecast: NOAA/NCEP Global Forecast System, via AWS Open Data.
- State borders: IBGE, malhas territoriais.
- Crop mask: International Food Policy Research Institute (IFPRI), 2026, "Global Spatially-Disaggregated Crop Production Statistics Data for 2020 Version 2.0 Release 2", https://doi.org/10.7910/DVN/SWPENT, Harvard Dataverse, V6. Not endorsed by IFPRI.
- Soy maps carry this credit in the last line of the image. Details in `DATA_SOURCES.md`.

## Licence

MIT for the code. See `LICENSE`. Data files have their own terms: see `DATA_SOURCES.md`.
