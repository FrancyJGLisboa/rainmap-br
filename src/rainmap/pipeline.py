"""Core calculation: GRIB precipitation -> grid clipped to a region and a crop mask."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import geo

MIN_MASK_PCT = 10          # a mask cell counts as crop when crop share >= 10 percent
DEFAULT_STEP = 0.05        # degrees, used when no crop mask is given
PAD = 0.5                  # degrees around the region when cutting the source grid


def read_grib(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (lat ascending, lon ascending in -180..180, tp in mm). tp is accumulated precipitation."""
    import eccodes

    with open(path, "rb") as fh:
        h = eccodes.codes_grib_new_from_file(fh)
        if h is None:
            raise ValueError(f"{path.name}: no GRIB message")
        try:
            short = eccodes.codes_get(h, "shortName")
            if short != "tp":
                raise ValueError(f"{path.name}: expected shortName 'tp', found '{short}'")
            ni, nj = eccodes.codes_get(h, "Ni"), eccodes.codes_get(h, "Nj")
            lats = eccodes.codes_get_array(h, "latitudes").reshape(nj, ni)[:, 0]
            lons = eccodes.codes_get_array(h, "longitudes").reshape(nj, ni)[0, :]
            vals = eccodes.codes_get_array(h, "values").reshape(nj, ni)
        finally:
            eccodes.codes_release(h)
    lon = np.where(lons > 180, lons - 360, lons).astype("float64")
    lat = lats.astype("float64")
    vals = vals.astype("float64")
    ys = np.argsort(lat)
    xs = np.argsort(lon)
    return lat[ys], lon[xs], vals[np.ix_(ys, xs)]


def _mask_window(mask_path: Path, box: tuple[float, float, float, float]):
    import rasterio
    from rasterio.windows import Window, from_bounds

    with rasterio.open(mask_path) as src:
        x0, y0, x1, y1 = box
        b = src.bounds
        x0, x1 = max(x0, b.left), min(x1, b.right)
        y0, y1 = max(y0, b.bottom), min(y1, b.top)
        win = from_bounds(x0, y0, x1, y1, transform=src.transform).round_offsets().round_lengths()
        win = win.intersection(Window(0, 0, src.width, src.height))
        arr = src.read(1, window=win)
        tr = src.window_transform(win)
        tag = src.tags().get("min_pct")
    ny, nx = arr.shape
    lon = tr.c + (np.arange(nx) + 0.5) * tr.a
    lat = tr.f + (np.arange(ny) + 0.5) * tr.e  # tr.e is negative: latitude decreases
    return lat, lon, arr, (float(tag) if tag else None)


def build_grid(grib: Path, rings: list[np.ndarray], mask_path: Path | None,
               step: float = DEFAULT_STEP, min_mask_pct: float | None = None) -> dict:
    s_lat, s_lon, s_val = read_grib(grib)
    x0, y0, x1, y1 = geo.bbox(rings)
    box = (x0, y0, x1, y1)

    if mask_path is not None:
        lat, lon, mask, tag_pct = _mask_window(mask_path, box)
        if min_mask_pct is None:
            min_mask_pct = tag_pct if tag_pct is not None else MIN_MASK_PCT
    else:
        lon = np.arange(x0 + step / 2, x1, step)
        lat = np.arange(y1 - step / 2, y0, -step)
        mask = None

    # cut the source grid around the region so the interpolation stays small
    sy = (s_lat >= y0 - PAD) & (s_lat <= y1 + PAD)
    sx = (s_lon >= x0 - PAD) & (s_lon <= x1 + PAD)
    if sy.sum() < 2 or sx.sum() < 2:
        raise ValueError("the GRIB grid does not cover the region")
    vals = geo.regrid_bilinear(s_lat[sy], s_lon[sx], s_val[np.ix_(sy, sx)], lat, lon)

    in_region = geo.inside(rings, lon, lat)
    valid = in_region.copy()
    if mask is not None:
        valid &= mask >= min_mask_pct
    out = np.where(valid, vals, np.nan).astype("float32")
    return {"lat": lat, "lon": lon, "values": out, "in_region": in_region, "valid": valid,
            "source_cells": int(sy.sum() * sx.sum()), "min_mask_pct": min_mask_pct if mask is not None else None}


def stats(grid: dict) -> dict:
    v = grid["values"][grid["valid"]]
    if v.size == 0:
        return {"cells_in_region": int(grid["in_region"].sum()), "cells_with_data": 0}
    return {
        "cells_in_region": int(grid["in_region"].sum()),
        "cells_with_data": int(v.size),
        "share_with_data": round(float(v.size / max(grid["in_region"].sum(), 1)), 4),
        "mm_min": round(float(v.min()), 2),
        "mm_mean": round(float(v.mean()), 2),
        "mm_p95": round(float(np.percentile(v, 95)), 2),
        "mm_max": round(float(v.max()), 2),
        "share_below_5mm": round(float((v < 5).mean()), 4),
    }
