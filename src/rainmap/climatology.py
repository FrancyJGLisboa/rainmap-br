"""The 'normal' for anomaly maps: the mean of past GFS forecasts for the same time of year.

Why the model's own past forecasts and not observed rain: GFS has its own wet or dry bias. When the forecast and the normal
come from the same model, that bias is in both and cancels in the difference.

Method, with no choice left to the caller:
- Past years only. The year of the forecast is never used. The archive starts on 2021-03-23 (GFS v16 layout).
- For each past year take the 00z cycles of the same calendar day, plus and minus 7 days (15 cycles per year).
- For each cycle take the same total precipitation (0-N hours) that the forecast uses. Average them cell by cell.
- If fewer than MIN_SAMPLES cycles can be read, stop. A short list is never accepted silently.

Limit: this is a short record (about 5 years), not a 30-year climate normal.
"""
from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import numpy as np

from . import pipeline
from .sources import gfs_aws
from .sources.gfs_aws import CorruptRecord, DataUnavailable

ARCHIVE_START = date(2021, 3, 23)   # first day of the GFS v16 layout on the AWS archive
CYCLE_HOUR = 0
HALF_WINDOW_DAYS = 7
MIN_SAMPLES = 30
WORKERS = 8
CAVEAT = "Short record (GFS v16 era, from 2021-03-23). Not a 30-year climate normal."


class BaselineError(RuntimeError):
    """The baseline cannot be built (exit code 3)."""


def baseline_cycles(target: datetime) -> list[datetime]:
    """The 00z cycles that make the normal for this target. Past years only, inside the archive."""
    out = []
    for year in range(ARCHIVE_START.year, target.year):
        try:
            centre = date(year, target.month, target.day)
        except ValueError:                       # 29 February in a year without it
            centre = date(year, target.month, target.day - 1)
        for off in range(-HALF_WINDOW_DAYS, HALF_WINDOW_DAYS + 1):
            d = centre + timedelta(days=off)
            if d >= ARCHIVE_START:
                out.append(datetime(d.year, d.month, d.day, CYCLE_HOUR, tzinfo=timezone.utc))
    return out


def _is_absent(exc: Exception) -> bool:
    """True when the server says 'not there' (403/404). Any other failure is a real error."""
    return str(exc).rstrip().endswith(("HTTP 403", "HTTP 404"))


def build(target: datetime, lead_hours: int, box: tuple[float, float, float, float], cache_dir,
          fetch=gfs_aws.fetch_apcp, read=pipeline.read_grib) -> dict:
    """Return {'lat','lon','mean', 'meta'} on the forecast's own grid, cut to the region box."""
    cycles = baseline_cycles(target)

    def one(c):
        try:
            return c, fetch(c, lead_hours, cache_dir), None
        except DataUnavailable as exc:
            return c, None, exc

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(one, cycles))

    total = None
    used, absent, corrupt, shas = [], [], [], []
    lat = lon = None
    for c, got, exc in results:
        if exc is not None:
            if isinstance(exc, CorruptRecord):
                corrupt.append(f"{c:%Y-%m-%d}")
                continue
            if _is_absent(exc):
                absent.append(f"{c:%Y-%m-%d}")
                continue
            raise BaselineError(f"baseline download failed for {c:%Y-%m-%d}: {exc}")
        path, info = got
        s_lat, s_lon, s_val, meta = read(path)
        if meta["stepRange"] != f"0-{lead_hours}":
            raise BaselineError(f"{path.name}: step range {meta['stepRange']}, expected 0-{lead_hours}")
        sy, sx = pipeline.crop_indices(s_lat, s_lon, box)
        if lat is None:
            lat, lon = s_lat[sy], s_lon[sx]
            total = np.zeros((len(lat), len(lon)))
        elif not (np.array_equal(lat, s_lat[sy]) and np.array_equal(lon, s_lon[sx])):
            raise BaselineError(f"{path.name}: grid differs from the other baseline files")
        total += s_val[np.ix_(sy, sx)]
        used.append(c)
        shas.append(info["grib_sha256"])

    if len(used) < MIN_SAMPLES:
        raise BaselineError(f"only {len(used)} baseline cycles could be read (need {MIN_SAMPLES}); "
                            f"{len(absent)} absent and {len(corrupt)} corrupt on the server")
    years = sorted({c.year for c in used})
    meta = {
        "kind": "gfs",
        "method": "mean of past GFS 0-N totals, 00z cycles, same calendar day +-%d days, past years only" % HALF_WINDOW_DAYS,
        "n_samples": len(used), "n_absent": len(absent), "absent_dates": absent,
        "n_corrupt": len(corrupt), "corrupt_dates": corrupt, "years": years,
        "first": f"{min(used):%Y-%m-%d}", "last": f"{max(used):%Y-%m-%d}",
        "grib_set_sha256": hashlib.sha256("".join(sorted(shas)).encode()).hexdigest(),
        "caveat": CAVEAT,
    }
    return {"lat": lat, "lon": lon, "mean": total / len(used), "meta": meta}
