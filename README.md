# rainmap-br

Rainfall **forecast** maps for Brazilian crop areas, from the NOAA GFS model.
One command. Same inputs give the same numbers. No Earth Engine and no account at run time.

Mapas de **previsão** de chuva para áreas agrícolas do Brasil, a partir do modelo GFS da NOAA.
Um comando. Mesma entrada, mesmos números. Sem Earth Engine e sem conta no uso diário.

## Quick start

```bash
uv run rainmap run --region MT --crop all --days 7        # latest forecast, Mato Grosso, 7 days
uv run rainmap schema                                       # every allowed value, as JSON
uv run pytest                                               # 20 tests, no network needed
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

`--crop soy` needs `data/masks/soy.tif`. The mask is **not in the repo yet**.
Build it once from the official MapBiomas GeoTIFF (no Earth Engine):

```bash
uv run python tools/build_mask.py --mapbiomas brasil_coverage_2023.tif --crop soy --out data/masks/soy.tif
```

Download the GeoTIFF from <https://brasil.mapbiomas.org/en/colecoes-mapbiomas/>.
Until the mask exists, `--crop soy` stops with exit code 4. `--crop all` works now.

## Reproducible, also for LLM agents

- The code decides. A bad value stops the run with a `Fix:` line (exit code 2).
- `SKILL.md` is the full instruction for an agent. It uses one command and one checklist.
- `tests/test_golden.py` keeps a real GFS file and its expected numbers. If the calculation changes, the test fails.
- Exit codes: 0 ok, 2 bad parameter, 3 forecast not available, 4 data file missing.

Limit: "same result" means same forecast cycle. A new GFS cycle gives a new map. Pass `--cycle` to repeat an old map.

## Data sources and credits

- Forecast: NOAA/NCEP Global Forecast System, via AWS Open Data (public domain).
- State borders: IBGE, malhas territoriais.
- Crop mask (when built): MapBiomas Brasil, Collection 9. Credit MapBiomas and follow its licence.

## Licence

MIT. See `LICENSE`.
