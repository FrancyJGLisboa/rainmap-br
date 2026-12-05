"""Core calculation: GRIB precipitation -> grid clipped to a region and a crop mask.

Rule: nothing is filled in silently. Every gap goes into grid["warnings"] and into the manifest.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import geo

MIN_MASK_PCT = 10          # used only when the mask file has no 'min_pct' tag
DEFAULT_STEP = 0.05        # degrees, used when no crop mask is given
PAD = 0.5                  # degrees around the region when cutting the source grid
OK_UNITS = {"kg m**-2"}    # GFS accumulated precipitation. 1 kg per square metre = 1 mm.


class GridError(RuntimeError):
    """The forecast grid cannot answer the request (exit code 3)."""


def read_grib(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, dict]:
    """Return (lat ascending, lon ascending in -180..180, tp in mm, meta). Stops if the message is not what we expect."""
    import eccodes

    with open(path, "rb") as fh:
        h = eccodes.codes_grib_new_from_file(fh)
        if h is None:
            raise GridError(f"{path.name}: no GRIB message")
        try:
            meta = {k: eccodes.codes_get(h, k) for k in ("shortName", "stepRange", "units")}
            if meta["shortName"] != "tp":
                raise GridError(f"{path.name}: expected shortName 'tp', found '{meta['shortName']}'")
            if meta["units"] not in OK_UNITS:
                raise GridError(f"{path.name}: unexpected units '{meta['units']}', expected one of {sorted(OK_UNITS)}")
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
    return lat[ys], lon[xs], vals[np.ix_(ys, xs)], meta


def crop_indices(s_lat: np.ndarray, s_lon: np.ndarray, box: tuple[float, float, float, float]):
    """Index masks that cut the source grid around the region box (plus PAD). Shared by forecast and baseline."""
    x0, y0, x1, y1 = box
    return (s_lat >= y0 - PAD) & (s_lat <= y1 + PAD), (s_lon >= x0 - PAD) & (s_lon <= x1 + PAD)


def _mask_window(mask_path: Path, box: tuple[float, float, float, float]):
    import rasterio
    from rasterio.windows import Window, from_bounds

    with rasterio.open(mask_path) as src:
        x0, y0, x1, y1 = box
        b = src.bounds
        nodata = src.nodata
        win = from_bounds(max(x0, b.left), max(y0, b.bottom), min(x1, b.right), min(y1, b.top),
                          transform=src.transform).round_offsets().round_lengths()
        win = win.intersection(Window(0, 0, src.width, src.height))
        arr = src.read(1, window=win)
        tr = src.window_transform(win)
        tag = src.tags().get("min_pct")
        info = {"bounds": (b.left, b.bottom, b.right, b.top), "res": abs(tr.a),
                "min_pct": float(tag) if tag else None, "nodata": nodata}
    ny, nx = arr.shape
    lon = tr.c + (np.arange(nx) + 0.5) * tr.a
    lat = tr.f + (np.arange(ny) + 0.5) * tr.e  # tr.e is negative: latitude decreases
    return lat, lon, arr, info


MIN_NORMAL_MM_PER_DAY = 0.5   # percent anomaly is shown only where the normal is at least this much per day
SCALES = ("percent", "mm")


def build_grid(grib: Path, rings: list[np.ndarray], mask_path: Path | None,
               step: float = DEFAULT_STEP, min_mask_pct: float | None = None,
               baseline: dict | None = None, scale: str = "percent", days: int = 7) -> dict:
    """Forecast grid. With 'baseline' (from climatology.build) the grid holds the anomaly instead."""
    s_lat, s_lon, s_val, gmeta = read_grib(grib)
    x0, y0, x1, y1 = geo.bbox(rings)
    box = (x0, y0, x1, y1)
    warnings: list[str] = []

    # The forecast grid must cover the whole region. Otherwise the interpolation would copy edge values.
    if not (s_lat.min() <= y0 and s_lat.max() >= y1 and s_lon.min() <= x0 and s_lon.max() >= x1):
        raise GridError(f"the forecast grid does not cover the region bounding box {box}")

    mask = None
    minfo = None
    if mask_path is not None:
        lat, lon, mask, minfo = _mask_window(mask_path, box)
        if min_mask_pct is None:
            min_mask_pct = minfo["min_pct"] if minfo["min_pct"] is not None else MIN_MASK_PCT
        if minfo["nodata"] is not None:
            mask = np.where(mask == minfo["nodata"], 0, mask)  # nodata is never crop
        # Count region cells that lie outside the mask file. They get no value, and we say so.
        ms = minfo["res"]
        glon = np.arange(x0 + ms / 2, x1, ms)
        glat = np.arange(y1 - ms / 2, y0, -ms)
        ins = geo.inside(rings, glon, glat)
        gx, gy = np.meshgrid(glon, glat)
        bl, bb, br, bt = minfo["bounds"]
        outside = ~((gx >= bl) & (gx <= br) & (gy >= bb) & (gy <= bt))
        gap = int((ins & outside).sum())
        if gap:
            warnings.append(f"mask_gap: {gap} of {int(ins.sum())} region cells lie outside the mask file and have no value")
    else:
        lon = np.arange(x0 + step / 2, x1, step)
        lat = np.arange(y1 - step / 2, y0, -step)

    sy, sx = crop_indices(s_lat, s_lon, box)
    vals = geo.regrid_bilinear(s_lat[sy], s_lon[sx], s_val[np.ix_(sy, sx)], lat, lon)

    in_region = geo.inside(rings, lon, lat)
    valid = in_region.copy()
    if mask is not None:
        valid &= mask >= min_mask_pct
    if not np.isfinite(vals[valid]).all():
        raise GridError("non-finite values inside the valid area")

    normal = None
    field = vals
    if baseline is not None:
        if scale not in SCALES:
            raise GridError(f"unknown anomaly scale '{scale}'")
        if not (baseline["lat"].shape == s_lat[sy].shape and baseline["lon"].shape == s_lon[sx].shape
                and np.allclose(baseline["lat"], s_lat[sy], atol=1e-6) and np.allclose(baseline["lon"], s_lon[sx], atol=1e-6)):
            raise GridError("the baseline grid is not the forecast grid")
        normal = geo.regrid_bilinear(s_lat[sy], s_lon[sx], baseline["mean"], lat, lon)
        if not np.isfinite(normal[valid]).all():
            raise GridError("non-finite normal inside the valid area")
        if scale == "mm":
            field = vals - normal
        else:
            floor = MIN_NORMAL_MM_PER_DAY * days
            ok = normal >= floor
            field = np.where(ok, 100.0 * (vals - normal) / np.where(ok, normal, 1.0), np.nan)
            undefined = int((valid & ~ok).sum())
            if undefined:
                warnings.append(f"percent_undefined: {undefined} of {int(valid.sum())} cells have a normal below {floor:g} mm and are blank. Use --scale mm to see them")
                valid = valid & ok
    out = np.where(valid, field, np.nan).astype("float32")
    return {"lat": lat, "lon": lon, "values": out, "in_region": in_region, "valid": valid,
            "forecast": np.where(valid, vals, np.nan).astype("float32"),
            "normal": None if normal is None else np.where(valid, normal, np.nan).astype("float32"),
            "source_cells": int(sy.sum() * sx.sum()), "min_mask_pct": min_mask_pct if mask is not None else None,
            "grib_meta": gmeta, "warnings": warnings, "kind": "forecast" if baseline is None else "anomaly",
            "scale": scale if baseline is not None else "mm"}


def stats(grid: dict) -> dict:
    v = grid["values"][grid["valid"]]
    n_region = int(grid["in_region"].sum())
    if v.size == 0:
        return {"cells_in_region": n_region, "cells_with_data": 0}
    if grid.get("kind") == "anomaly":
        f = grid["forecast"][grid["valid"]]
        n = grid["normal"][grid["valid"]]
        unit = "pct" if grid["scale"] == "percent" else "mm"
        return {
            "cells_in_region": n_region, "cells_with_data": int(v.size),
            "share_with_data": round(float(v.size / max(n_region, 1)), 4),
            "forecast_mm_mean": round(float(f.mean()), 2), "normal_mm_mean": round(float(n.mean()), 2),
            f"anomaly_{unit}_mean_of_cells": round(float(v.mean()), 2),
            f"anomaly_{unit}_p5": round(float(np.percentile(v, 5)), 2),
            f"anomaly_{unit}_p95": round(float(np.percentile(v, 95)), 2),
            "share_wetter_than_normal": round(float((f > n).mean()), 4),
            "anomaly_of_means_pct": round(float(100.0 * (f.mean() - n.mean()) / n.mean()), 2) if n.mean() > 0 else None,
        }
    return {
        "cells_in_region": n_region,
        "cells_with_data": int(v.size),
        "share_with_data": round(float(v.size / max(n_region, 1)), 4),
        "mm_min": round(float(v.min()), 2),
        "mm_mean": round(float(v.mean()), 2),
        "mm_p95": round(float(np.percentile(v, 95)), 2),
        "mm_max": round(float(v.max()), 2),
        "share_below_5mm": round(float((v < 5).mean()), 4),
    }
