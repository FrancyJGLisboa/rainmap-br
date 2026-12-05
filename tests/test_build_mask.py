import importlib.util
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

spec = importlib.util.spec_from_file_location("build_mask", Path(__file__).parents[1] / "tools" / "build_mask.py")
bm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bm)


def test_percent_per_coarse_cell(tmp_path):
    res = 0.00025                      # fine pixel
    src, out = tmp_path / "mb.tif", tmp_path / "soy.tif"
    a = np.zeros((400, 400), dtype="uint8")   # 4 x 4 coarse cells of 100 x 100 fine pixels (step 0.025)
    a[:, :100] = 39                    # first coarse column is 100 percent soy
    a[:100, 100:150] = 39              # second column, first row: half soy
    a[:, 300:] = 41                    # other crop: must not count
    with rasterio.open(src, "w", driver="GTiff", height=400, width=400, count=1, dtype="uint8",
                       crs="EPSG:4326", transform=from_origin(-56.0, -12.0, res, res)) as d:
        d.write(a, 1)
    bm.build(str(src), [39], str(out), 0.025, strip_rows=200)
    with rasterio.open(out) as r:
        m = r.read(1)
    assert m.shape == (4, 4)
    assert m[:, 0].tolist() == [100, 100, 100, 100]
    assert m[0, 1] == 50 and m[1, 1] == 0 and m[:, 3].sum() == 0
