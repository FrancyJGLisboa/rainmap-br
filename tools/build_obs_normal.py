"""Build the observed-rain normal: src/rainmap/data/normals/merge_daily_0p25_<y0>-<y1>.npz

Source: MERGE daily precipitation analysis, CPTEC/INPE (gauges + satellite, 0.1 degree), public FTP, no login.
Run once (about 50 minutes for 25 years, about 4 GB downloaded, nothing of it is kept). Not needed at run time.

What it makes: for each calendar day, the mean DAILY rain (mm) over the years, on the 0.25 degree GFS lattice,
smoothed with plus and minus 7 days. A normal for any window of N days is then the sum of the daily normals,
because the mean of a sum is the sum of the means. So one file serves every --days value (1 to 16).

Calendar slots: 366 (leap-year calendar). 29 February has few samples, and the smoothing fills it.
Per-year partial results are saved in --work, so an interrupted run continues where it stopped.

Usage: uv run python tools/build_obs_normal.py --years 2001-2025 --work /tmp/obs_work --out src/rainmap/data/normals/merge_daily_0p25_2001-2025.npz
"""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import requests

URL = "https://ftp.cptec.inpe.br/modelos/tempo/MERGE/GPM/DAILY/{y}/{m}/MERGE_CPTEC_{y}{m}{d}.grib2"
STEP = 0.25
LAT0, LAT1 = -36.0, 7.0          # domain: Brazil plus a margin, on the 0.25 degree GFS lattice
LON0, LON1 = -76.0, -31.0
HALF_WINDOW = 7
MIN_COUNT = 100                  # a smoothed slot needs at least this many daily samples per cell
LAT = np.arange(LAT0, LAT1 + STEP / 2, STEP)
LON = np.arange(LON0, LON1 + STEP / 2, STEP)
CITATION = ("Rozante, J. R., Moreira, D. S., Goncalves, L. G. G., Vila, D. A. (2010). Combining TRMM and surface observations of "
            "precipitation: technique and validation over South America. Weather and Forecasting 25(3), 885-894. "
            "doi:10.1175/2010WAF2222325.1. Data: CPTEC/INPE, MERGE.")
LEAP_START = date(2000, 1, 1)


def slot(d: date) -> int:
    """Slot 0..365 of the calendar day, always counted in a leap year."""
    return (date(2000, d.month, d.day) - LEAP_START).days


def fetch(day: date, retries: int = 3):
    """Return the GRIB bytes, or None when the server says the file does not exist (404)."""
    u = URL.format(y=f"{day:%Y}", m=f"{day:%m}", d=f"{day:%d}")
    last = None
    for k in range(retries):
        try:
            r = requests.get(u, timeout=60)
            if r.status_code == 404:
                return None
            if r.status_code == 200 and r.content[:4] == b"GRIB":
                return r.content
            last = f"HTTP {r.status_code}"
        except requests.RequestException as exc:
            last = type(exc).__name__
        time.sleep(2 ** k)
    raise RuntimeError(f"{u}: {last}")


def read_precip(data: bytes):
    """First message = daily precipitation (kg m-2). 9999 = missing."""
    import eccodes
    h = eccodes.codes_new_from_message(data[: int.from_bytes(data[8:16], "big")])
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
    lon = lo0 + dx * np.arange(ni)
    return la0 + dy * np.arange(nj), np.where(lon > 180, lon - 360, lon), v


def bin_to_lattice(lat, lon, v):
    """Mean of the valid fine cells inside each 0.25 degree cell. NaN where a cell has none. Returns (mean, valid count)."""
    iy = np.floor((lat - (LAT0 - STEP / 2)) / STEP).astype(int)
    ix = np.floor((lon - (LON0 - STEP / 2)) / STEP).astype(int)
    ky = (iy >= 0) & (iy < len(LAT))
    kx = (ix >= 0) & (ix < len(LON))
    v = v[np.ix_(ky, kx)]
    iy, ix = iy[ky], ix[kx]
    valid = np.isfinite(v)
    flat = (iy[:, None] * len(LON) + ix[None, :]).ravel()
    s = np.bincount(flat, weights=np.where(valid, v, 0.0).ravel(), minlength=len(LAT) * len(LON))
    c = np.bincount(flat, weights=valid.ravel().astype(float), minlength=len(LAT) * len(LON))
    shape = (len(LAT), len(LON))
    s, c = s.reshape(shape), c.reshape(shape)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(c > 0, s / c, np.nan)
    return mean


def day_field(day: date):
    data = fetch(day)
    if data is None:
        return None
    lat, lon, v = read_precip(data)
    return bin_to_lattice(lat, lon, v)


def do_year(year: int, work: Path, workers: int, last_day: date | None = None) -> dict:
    out = work / f"year_{year}.npz"
    if out.exists():
        return {"year": year, "cached": True}
    days = []
    d = date(year, 1, 1)
    end = date(year, 12, 31)
    while d <= end:
        days.append(d)
        d += timedelta(days=1)
    sums = np.zeros((366, len(LAT), len(LON)))
    counts = np.zeros((366, len(LAT), len(LON)), dtype="int32")
    missing = []
    with ThreadPoolExecutor(workers) as pool:
        for d, f in zip(days, pool.map(day_field, days)):
            if f is None:
                missing.append(f"{d:%Y-%m-%d}")
                continue
            ok = np.isfinite(f)
            sums[slot(d)] += np.where(ok, f, 0.0)
            counts[slot(d)] += ok
    np.savez_compressed(out, sums=sums, counts=counts, missing=np.array(missing), n_days=len(days))
    return {"year": year, "missing": len(missing)}


def combine(work: Path, years: list[int]) -> tuple[np.ndarray, dict]:
    sums = np.zeros((366, len(LAT), len(LON)))
    counts = np.zeros((366, len(LAT), len(LON)))
    missing = []
    for y in years:
        z = np.load(work / f"year_{y}.npz")
        sums += z["sums"]
        counts += z["counts"]
        missing += [str(m) for m in z["missing"]]
    ssum = np.zeros_like(sums)
    scnt = np.zeros_like(counts)
    for k in range(-HALF_WINDOW, HALF_WINDOW + 1):       # circular smoothing over the 366 slots
        ssum += np.roll(sums, -k, axis=0)
        scnt += np.roll(counts, -k, axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(scnt >= MIN_COUNT, ssum / scnt, np.nan)
    meta = {"n_missing_days": len(missing), "missing_days_first20": missing[:20],
            "min_smoothed_count": int(scnt[np.isfinite(mean)].min()) if np.isfinite(mean).any() else 0,
            "share_cells_nan": round(float(np.isnan(mean).mean()), 4)}
    return mean, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", default="2001-2025")
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    y0, y1 = (int(x) for x in a.years.split("-"))
    years = list(range(y0, y1 + 1))
    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    for y in years:
        t = time.time()
        info = do_year(y, work, a.workers)
        print(f"year {y}: {info} ({time.time() - t:.0f}s)", flush=True)
    mean, cmeta = combine(work, years)
    q = np.where(np.isfinite(mean), np.clip(np.rint(mean * 100), 0, 65534), 65535).astype("uint16")
    meta = {"dataset": "MERGE daily precipitation, CPTEC/INPE, 0.1 degree, binned to 0.25 degree", "years": [y0, y1],
            "unit": "mm per day, stored x100 as uint16, 65535 = no data", "smoothing": f"calendar slot +-{HALF_WINDOW} days",
            "day_definition": "a MERGE day is the 24 hours that end at 12 UTC", "citation": CITATION,
            "source_url_pattern": URL, "lattice": {"lat": [LAT0, LAT1], "lon": [LON0, LON1], "step": STEP}, **cmeta}
    np.savez_compressed(a.out, lat=LAT, lon=LON, mm100=q, meta=np.array(json.dumps(meta, sort_keys=True)))
    print("wrote", a.out, Path(a.out).stat().st_size, "bytes;", cmeta, flush=True)


if __name__ == "__main__":
    main()
