"""Independent check of the anomaly 'normal'. Needs network. Not part of the normal run.

The normal in rainmap is the mean of past GFS forecasts. This script compares it with OBSERVED rain, the MERGE daily
analysis from CPTEC/INPE (gauges + satellite, 0.1 degree), for the same dates, the same region and the same soy cells.
It prints how far the GFS-based normal is from the observed one, so the user can see the model bias.

Dates: a GFS cycle at 00z on day D covers D 00z to D+7 00z. A MERGE file is the 24 hours that end at 12z.
The seven files D+1 .. D+7 cover D 12z to D+7 12z. The 12 hour shift is a known approximation.

Usage: uv run python tools/check_baseline_vs_merge.py --region MT --days 7 --cycle 2026-12-05T06 --cache .cache
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import numpy as np
import requests

from rainmap import climatology, geo, params as P, pipeline

URL = "https://ftp.cptec.inpe.br/modelos/tempo/MERGE/GPM/DAILY/{y}/{m}/MERGE_CPTEC_{y}{m}{d}.grib2"


def fetch_merge(day, cache: Path) -> Path:
    path = cache / f"MERGE_CPTEC_{day:%Y%m%d}.grib2"
    if not path.exists():
        r = requests.get(URL.format(y=f"{day:%Y}", m=f"{day:%m}", d=f"{day:%d}"), timeout=60)
        r.raise_for_status()
        if r.content[:4] != b"GRIB":
            raise RuntimeError(f"{day}: not a GRIB file")
        path.write_bytes(r.content)
    return path


def read_precip(path: Path):
    """The first message is the daily precipitation (kg m-2). Missing value is 9999."""
    import eccodes
    with open(path, "rb") as f:
        h = eccodes.codes_grib_new_from_file(f)
        try:
            ni, nj = eccodes.codes_get(h, "Ni"), eccodes.codes_get(h, "Nj")
            la0 = eccodes.codes_get(h, "latitudeOfFirstGridPointInDegrees")
            lo0 = eccodes.codes_get(h, "longitudeOfFirstGridPointInDegrees")
            dx = eccodes.codes_get(h, "iDirectionIncrementInDegrees")
            dy = eccodes.codes_get(h, "jDirectionIncrementInDegrees")
            v = eccodes.codes_get_array(h, "values").reshape(nj, ni).astype("float64")
        finally:
            eccodes.codes_release(h)
    v = np.where(v >= 9990, np.nan, v)
    lat = la0 + dy * np.arange(nj)
    lon = lo0 + dx * np.arange(ni)
    lon = np.where(lon > 180, lon - 360, lon)
    return lat, lon, v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", default="MT")
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--cycle", required=True)
    ap.add_argument("--cache", default=".cache")
    ap.add_argument("--forecast-mean-mm", type=float, help="forecast mean over the same cells, from manifest stats.forecast_mm_mean")
    a = ap.parse_args()
    p = P.validate(a.region, "soy", a.days, a.cycle)
    cycle = P.parse_cycle(a.cycle)
    cache = Path(a.cache)
    rings = geo.region_rings(p.region, geo.load_boundaries())
    box = geo.bbox(rings)

    gfs = climatology.build(cycle, p.lead_hours, box, cache)
    skip = set(gfs["meta"]["corrupt_dates"]) | set(gfs["meta"]["absent_dates"])
    dates = [c for c in climatology.baseline_cycles(cycle) if f"{c:%Y-%m-%d}" not in skip]

    need = sorted({c + timedelta(days=k) for c in dates for k in range(1, p.days + 1)})
    mcache = cache / "merge"
    mcache.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(8) as pool:
        paths = dict(zip(need, pool.map(lambda d: fetch_merge(d, mcache), need)))

    day_arrays, lat_m, lon_m = {}, None, None
    for d, pth in paths.items():
        la, lo, v = read_precip(pth)
        if lat_m is None:
            sy = (la >= box[1] - 0.5) & (la <= box[3] + 0.5)
            sx = (lo >= box[0] - 0.5) & (lo <= box[2] + 0.5)
            lat_m, lon_m = la[sy], lo[sx]
        day_arrays[d] = v[np.ix_(sy, sx)]
    tot = np.zeros((len(lat_m), len(lon_m)))
    for c in dates:
        tot += sum(day_arrays[c + timedelta(days=k)] for k in range(1, p.days + 1))
    merge_mean = tot / len(dates)

    mask_path = geo.ASSETS / "masks" / "soy.tif"
    lat, lon, mask, info = pipeline._mask_window(mask_path, box)
    valid = geo.inside(rings, lon, lat) & (mask >= (info["min_pct"] or 1))
    g = geo.regrid_bilinear(gfs["lat"], gfs["lon"], gfs["mean"], lat, lon)[valid]
    m = geo.regrid_bilinear(lat_m, lon_m, np.nan_to_num(merge_mean, nan=0.0), lat, lon)[valid]
    r = float(np.corrcoef(g, m)[0, 1])
    out = {"region": p.region, "days": p.days, "cycles_used": len(dates), "soy_cells": int(valid.sum()),
           "gfs_normal_mm_mean": round(float(g.mean()), 2), "merge_observed_mm_mean": round(float(m.mean()), 2),
           "gfs_over_observed_ratio": round(float(g.mean() / m.mean()), 3), "spatial_correlation_r": round(r, 3)}
    if a.forecast_mean_mm:
        out["forecast_mm_mean"] = a.forecast_mean_mm
        out["anomaly_pct_vs_gfs_normal"] = round(100 * (a.forecast_mean_mm - g.mean()) / g.mean(), 1)
        out["anomaly_pct_vs_observed_normal"] = round(100 * (a.forecast_mean_mm - m.mean()) / m.mean(), 1)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
