"""Regression guard. A fixed GRIB (real GFS data, cycle 2025-11-24 18z, 0-7 day total) must give the same numbers.

If this test fails, the calculation changed. Do not edit the numbers to make it pass.
Read the diff first. Change them only if the change is intended and explained in the commit.
"""
from pathlib import Path

import numpy as np

from rainmap import geo, pipeline

FIX = Path(__file__).parent / "fixtures" / "gfs_2025112418_apcp_0-168h.grib2"
GOLDEN_MT = {"cells_in_region": 30124, "cells_with_data": 30124, "mm_min": 3.85, "mm_mean": 32.12,
             "mm_p95": 61.73, "mm_max": 177.08}


def test_mt_numbers_are_stable():
    rings = geo.region_rings("MT", geo.load_boundaries())
    grid = pipeline.build_grid(FIX, rings, None)
    st = pipeline.stats(grid)
    for k, v in GOLDEN_MT.items():
        assert st[k] == v, (k, st[k], v)


def test_same_input_same_array():
    rings = geo.region_rings("MT", geo.load_boundaries())
    a = pipeline.build_grid(FIX, rings, None)["values"]
    b = pipeline.build_grid(FIX, rings, None)["values"]
    assert np.array_equal(a, b, equal_nan=True)


def test_mask_filters_cells(tmp_path):
    import rasterio
    from rasterio.transform import from_origin

    rings = geo.region_rings("MT", geo.load_boundaries())
    # synthetic mask: crop only in the western half of a Brazil-wide grid
    nx, ny, step = 1640, 1560, 0.025
    arr = np.zeros((ny, nx), dtype="uint8")
    arr[:, : nx // 2] = 100
    p = tmp_path / "m.tif"
    with rasterio.open(p, "w", driver="GTiff", height=ny, width=nx, count=1, dtype="uint8", crs="EPSG:4326",
                       transform=from_origin(-74.0, 6.0, step, step)) as d:
        d.write(arr, 1)
    full = pipeline.stats(pipeline.build_grid(FIX, rings, p))
    assert 0 < full["cells_with_data"] < full["cells_in_region"]
