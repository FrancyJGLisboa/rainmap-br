"""Build src/rainmap/data/masks/<crop>.tif (percent of each cell that is the crop, 0-100) from a MapBiomas GeoTIFF.

Run once per MapBiomas release. Not needed at run time. No Earth Engine and no login.

1. Download the Brazil land cover GeoTIFF for one year from https://brasil.mapbiomas.org/en/colecoes-mapbiomas/
2. Run:  uv run python tools/build_mask.py --mapbiomas brasil_coverage_2023.tif --crop soy --out src/rainmap/data/masks/soy.tif

Class ids (MapBiomas Collection 9 legend): soy = 39. Other temporary crops = 41 (corn is inside this class).
The output grid is a coarse grid (default 0.025 degrees, about 2.8 km) so the file stays small.
"""
import argparse
from pathlib import Path

import numpy as np

CLASSES = {"soy": [39]}


def build(src_path: str, classes: list[int], out: str, step: float, strip_rows: int = 2400) -> None:
    import rasterio
    from rasterio.transform import from_origin

    with rasterio.open(src_path) as src:
        fx = int(round(step / abs(src.transform.a)))
        fy = int(round(step / abs(src.transform.e)))
        if fx < 1 or fy < 1:
            raise SystemExit("step is smaller than the source pixel")
        strip_rows -= strip_rows % fy
        ny, nx = src.height // fy, src.width // fx
        out_arr = np.zeros((ny, nx), dtype="uint8")
        for row in range(0, ny * fy, strip_rows):
            h = min(strip_rows, ny * fy - row)
            a = src.read(1, window=((row, row + h), (0, nx * fx)))
            hit = np.isin(a, classes).astype("float32")
            blocks = hit.reshape(h // fy, fy, nx, fx).mean(axis=(1, 3))
            out_arr[row // fy: row // fy + h // fy] = np.rint(blocks * 100).astype("uint8")
        tr = from_origin(src.transform.c, src.transform.f, fx * abs(src.transform.a), fy * abs(src.transform.e))
        with rasterio.open(out, "w", driver="GTiff", height=ny, width=nx, count=1, dtype="uint8",
                           crs=src.crs, transform=tr, nodata=255, compress="deflate") as dst:
            dst.write(out_arr, 1)
            dst.update_tags(source=Path(src_path).name, classes=",".join(map(str, classes)), unit="percent of cell")
    print("wrote", out, out_arr.shape, "cells with crop:", int((out_arr > 0).sum()))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mapbiomas", required=True)
    ap.add_argument("--crop", default="soy", choices=list(CLASSES))
    ap.add_argument("--out", required=True)
    ap.add_argument("--step", type=float, default=0.025)
    a = ap.parse_args()
    build(a.mapbiomas, CLASSES[a.crop], a.out, a.step)
