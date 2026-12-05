"""Regression guard. A fixed GRIB (real GFS data) must give the same numbers.

If this test fails, the calculation changed. Do not edit golden.json to make it pass.
Read the diff first. Change the numbers only if the change is intended and explained in the commit.
"""
import json

import numpy as np

from rainmap import geo, pipeline

G = json.loads((geo.ASSETS / "fixtures" / "golden.json").read_text())
FIX = geo.ASSETS / "fixtures" / G["fixture"]


def _grid():
    return pipeline.build_grid(FIX, geo.region_rings(G["region"], geo.load_boundaries()), None)


def test_numbers_are_stable():
    st = pipeline.stats(_grid())
    for k, v in G["stats"].items():
        assert st[k] == v, (k, st[k], v)


def test_grib_is_the_accumulation_we_claim():
    assert _grid()["grib_meta"]["stepRange"] == G["step_range"]


def test_same_input_same_array():
    a, b = _grid()["values"], _grid()["values"]
    assert np.array_equal(a, b, equal_nan=True)


def test_mask_filters_cells(tmp_path):
    import rasterio
    from rasterio.transform import from_origin

    rings = geo.region_rings("MT", geo.load_boundaries())
    nx, ny, step = 1640, 1560, 0.025
    arr = np.zeros((ny, nx), dtype="uint8")
    arr[:, : nx // 2] = 100
    p = tmp_path / "m.tif"
    with rasterio.open(p, "w", driver="GTiff", height=ny, width=nx, count=1, dtype="uint8", crs="EPSG:4326",
                       transform=from_origin(-74.0, 6.0, step, step)) as d:
        d.write(arr, 1)
    st = pipeline.stats(pipeline.build_grid(FIX, rings, p))
    assert 0 < st["cells_with_data"] < st["cells_in_region"]
