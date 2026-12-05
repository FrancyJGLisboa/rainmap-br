"""Independent check of the observed normal (MERGE) against a second observation: NOAA CPC global gauge analysis (0.5 degree).

Needs network. Not part of the normal run. Both normals use the same estimator, over the same years, for the same cells:
the mean, over the years and over start days -7..+7 around the cycle date, of the N-day rain total.
MERGE comes from the partial files that tools/build_obs_normal.py keeps in its --work folder.
CPC files are about 66 MB per year (precip.YYYY.nc, NOAA PSL). A CPC day is taken as 00-24 UTC (days D .. D+N-1).

Usage: uv run python tools/check_obs_normal_vs_cpc.py --region MT --days 7 --cycle 2026-12-05T00 --years 2016-2025 --work /tmp/obs_work --cache .cache/cpc
"""
import argparse
import importlib.util
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import requests

from rainmap import geo, normals, params as P, pipeline

CPC = "https://downloads.psl.noaa.gov/Datasets/cpc_global_precip/precip.{y}.nc"
spec = importlib.util.spec_from_file_location("bon", Path(__file__).with_name("build_obs_normal.py"))
bon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bon)


def cpc_file(year: int, cache: Path) -> Path:
    p = cache / f"precip.{year}.nc"
    if not p.exists():
        r = requests.get(CPC.format(y=year), timeout=600)
        r.raise_for_status()
        p.write_bytes(r.content)
    return p


def cpc_window_means(years, centre: date, days: int, box, cache: Path):
    """Mean over years and start offsets -7..+7 of the N-day total, on the CPC 0.5 degree cells of the box."""
    import rasterio
    from rasterio.windows import from_bounds

    x0, y0, x1, y1 = box
    totals, n, grid = None, 0, None
    for y in years:
        with rasterio.open(f"NETCDF:{cpc_file(y, cache)}:precip") as s:
            win = from_bounds(x0 % 360 - 0.5, y0 - 0.5, x1 % 360 + 0.5, y1 + 0.5, transform=s.transform).round_offsets().round_lengths()
            if grid is None:
                tr = s.window_transform(win)
                nx, ny = int(win.width), int(win.height)
                grid = (tr.f + (np.arange(ny) + 0.5) * tr.e, tr.c + (np.arange(nx) + 0.5) * tr.a - 360.0)
                totals = np.zeros((ny, nx))
            c = date(y, centre.month, centre.day)
            for off in range(-normals_half, normals_half + 1):
                first = c + timedelta(days=off)
                last = first + timedelta(days=days - 1)
                if first.year != y or last.year != y:
                    continue
                idx = [(first + timedelta(days=k) - date(y, 1, 1)).days + 1 for k in range(days)]
                a = s.read(idx, window=win).astype("float64")
                a[a < -1e30] = np.nan
                totals += a.sum(axis=0)
                n += 1
    return grid[0], grid[1], totals / n, n


normals_half = bon.HALF_WINDOW


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", default="MT")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--cycle", required=True)
    ap.add_argument("--years", default="2016-2025")
    ap.add_argument("--work", required=True)
    ap.add_argument("--cache", default=".cache/cpc")
    a = ap.parse_args()
    y0, y1 = (int(v) for v in a.years.split("-"))
    years = list(range(y0, y1 + 1))
    p = P.validate(a.region, "soy", a.days, a.cycle)
    cycle = P.parse_cycle(a.cycle)
    Path(a.cache).mkdir(parents=True, exist_ok=True)
    rings = geo.region_rings(p.region, geo.load_boundaries())
    box = geo.bbox(rings)

    # MERGE: the same years, from the build tool's partial files. Normal for the window = sum of weighted daily slot means.
    mean_slots, _ = bon.combine(Path(a.work), years)
    sy, sx = pipeline.crop_indices(bon.LAT, bon.LON, box)
    merge = np.zeros((int(sy.sum()), int(sx.sum())))
    for d, w in normals.window_weights(cycle, p.lead_hours).items():
        merge += w * mean_slots[normals.slot(d)][np.ix_(sy, sx)]

    cl, co, cpc, n = cpc_window_means(years, date(cycle.year, cycle.month, cycle.day), p.days, box, Path(a.cache))

    mask_path = geo.ASSETS / "masks" / "soy.tif"
    lat, lon, mask, info = pipeline._mask_window(mask_path, box)
    valid = geo.inside(rings, lon, lat) & (mask >= (info["min_pct"] or 1))
    m = geo.regrid_bilinear(bon.LAT[sy], bon.LON[sx], merge, lat, lon)[valid]
    order_lat = np.argsort(cl)
    c = geo.regrid_bilinear(cl[order_lat], co, np.nan_to_num(cpc[order_lat], nan=0.0), lat, lon)[valid]
    print(json.dumps({"region": p.region, "days": p.days, "years": a.years, "soy_cells": int(valid.sum()),
                      "cpc_start_windows_used": n, "merge_normal_mm_mean": round(float(m.mean()), 2),
                      "cpc_normal_mm_mean": round(float(c.mean()), 2),
                      "merge_over_cpc_ratio": round(float(m.mean() / c.mean()), 3),
                      "spatial_correlation_r": round(float(np.corrcoef(m, c)[0, 1]), 3)}, indent=2))


if __name__ == "__main__":
    main()
