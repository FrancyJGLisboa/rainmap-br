"""Build src/rainmap/data/masks/<crop>.tif from a MapSPAM harvested-area table (CSV or ZIP with one CSV).

No Earth Engine. No login. Works for any country in the table, so the same tool serves any geography.
Output: uint8 GeoTIFF, percent of each 5 arc-minute cell (about 9 km) that is harvested with the crop (0-100).
The tag 'min_pct' tells rainmap the smallest percent that counts as crop.

Example:
  python tools/build_mask_spam.py --table crop_mask_selected.zip --column SOYB_A --country Brazil --out src/rainmap/data/masks/soy.tif

Column names follow MapSPAM: SOYB_A soybean, MAIZ_A maize, WHEA_A wheat, RICE_A rice, SUGC_A sugarcane, COTT_A cotton.
"""
import argparse
import csv
import io
import math
import zipfile
from pathlib import Path

import numpy as np

STEP = 5 / 60  # 5 arc-minutes


def cell_area_ha(lat: float) -> float:
    km = 111.32 * STEP
    return km * km * math.cos(math.radians(lat)) * 100.0


def _open(table: str):
    if table.endswith(".zip"):
        z = zipfile.ZipFile(table)
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        return io.TextIOWrapper(z.open(name), encoding="utf-8")
    return open(table, newline="", encoding="utf-8")


def build(table: str, column: str, country: str, out: str, min_pct: float) -> dict:
    import rasterio
    from rasterio.transform import from_origin

    pts = []
    with _open(table) as fh:
        for row in csv.DictReader(fh):
            if row["ADM0_NAME"] == country:
                pts.append((float(row["x"]), float(row["y"]), float(row[column] or 0.0)))
    if not pts:
        raise SystemExit(f"no rows for country '{country}'")
    xs = np.array([p[0] for p in pts])
    ys = np.array([p[1] for p in pts])
    left, top = xs.min() - STEP / 2, ys.max() + STEP / 2
    nx = int(round((xs.max() - xs.min()) / STEP)) + 1
    ny = int(round((ys.max() - ys.min()) / STEP)) + 1
    arr = np.zeros((ny, nx), dtype="uint8")
    total_ha = 0.0
    for x, y, ha in pts:
        j = int(round((x - xs.min()) / STEP))
        i = int(round((ys.max() - y) / STEP))
        pct = min(100.0, 100.0 * ha / cell_area_ha(y))
        arr[i, j] = int(round(pct))
        total_ha += ha
    with rasterio.open(out, "w", driver="GTiff", height=ny, width=nx, count=1, dtype="uint8", crs="EPSG:4326",
                       transform=from_origin(left, top, STEP, STEP), nodata=255, compress="deflate") as dst:
        dst.write(arr, 1)
        dst.update_tags(source="IFPRI SPAM 2020 harvested area, avg 2019-2021 (doi:10.7910/DVN/SWPENT)", column=column, country=country,
                        unit="percent of cell", min_pct=str(min_pct))
    info = {"out": out, "shape": arr.shape, "cells_with_crop": int((arr > 0).sum()), "total_ha": round(total_ha)}
    print(info)
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", required=True)
    ap.add_argument("--column", default="SOYB_A")
    ap.add_argument("--country", default="Brazil")
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-pct", type=float, default=1.0)
    a = ap.parse_args()
    build(a.table, a.column, a.country, a.out, a.min_pct)
