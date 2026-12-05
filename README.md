# rainmap-br

Rainfall **forecast** maps for Brazilian crop areas, from the NOAA GFS model.
One command. Same inputs give the same numbers. No Earth Engine and no account at run time.

Mapas de **previsão** de chuva para áreas agrícolas do Brasil, a partir do modelo GFS da NOAA.
Um comando. Mesma entrada, mesmos números. Sem Earth Engine e sem conta no uso diário.

## Quick start

```bash
uv run rainmap run --region MT --crop all --days 7        # latest forecast, Mato Grosso, 7 days
uv run rainmap schema                                       # every allowed value, as JSON
uv run pytest                                               # 21 tests, no network needed
```

Output (folder `outputs/MT_all_7d_<cycle>/`):
- `*.png` the map
- `*.tif` the same data, GeoTIFF (EPSG:4326, mm)
- `manifest.json` the proof: cycle, source URL, file hashes, statistics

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
| State borders | `data/boundaries/br_uf.geojson` (IBGE, in the repo) | no network |
| Crop mask | `data/masks/<crop>.tif` (built once from MapBiomas) | no network |

## Crop mask (soy)

`--crop soy` needs `data/masks/soy.tif`. The mask **is in the repo** (built from IFPRI SPAM 2020, see `DATA_SOURCES.md` for the citation).
To rebuild it or to make a mask for another crop or country, use one of two ways, no Earth Engine:

**A. MapSPAM table** (about 9 km cells, any country in the table):

```bash
uv run python tools/build_mask_spam.py --table crop_mask_selected.zip --column SOYB_A --country Brazil --out data/masks/soy.tif
```

The table is the IFPRI SPAM 2020 harvested-area data (average 2019-2021): <https://doi.org/10.7910/DVN/SWPENT>.
Cite IFPRI as the source if you share a mask made from it (see `DATA_SOURCES.md`).

**B. MapBiomas GeoTIFF** (finer, Brazil only):

```bash
uv run python tools/build_mask.py --mapbiomas brasil_coverage_2023.tif --crop soy --out data/masks/soy.tif
```

Download the GeoTIFF from <https://brasil.mapbiomas.org/en/colecoes-mapbiomas/>. This route is tested only with synthetic data.

If the mask file is deleted, `--crop soy` stops with exit code 4. `--crop all` always works.
Method A reads harvested area. It is not a land-cover map, so it shows where soy is grown, not exact field edges.

## Reproducible, also for LLM agents

- The code decides. A bad value stops the run with a `Fix:` line (exit code 2).
- `SKILL.md` is the full instruction for an agent. It uses one command and one checklist.
- `tests/test_golden.py` keeps a real GFS file and its expected numbers. If the calculation changes, the test fails.
- Exit codes: 0 ok, 2 bad parameter, 3 forecast not available, 4 data file missing.

Limit: "same result" means same forecast cycle. A new GFS cycle gives a new map. Pass `--cycle` to repeat an old map.

## Data sources and credits

- Forecast: NOAA/NCEP Global Forecast System, via AWS Open Data (public domain).
- State borders: IBGE, malhas territoriais.
- Crop mask: International Food Policy Research Institute (IFPRI), 2026, "Global Spatially-Disaggregated Crop Production Statistics Data for 2020 Version 2.0 Release 2", https://doi.org/10.7910/DVN/SWPENT, Harvard Dataverse, V6. See `DATA_SOURCES.md`.
- Maps carry the line "Fonte: NOAA GFS via AWS Open Data". The soy mask source is credited here and in `DATA_SOURCES.md`.

## Licence

MIT. See `LICENSE`.
