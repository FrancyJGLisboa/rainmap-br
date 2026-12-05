"""NOAA GFS 0.25 degree from the AWS Open Data bucket (no account, no key).

Only the accumulated-precipitation record is downloaded, by HTTP byte range (about 0.4 MB, not 500 MB).
"""
from __future__ import annotations

import hashlib
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

BUCKET = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
TIMEOUT = 60
RETRIES = 3


class DataUnavailable(RuntimeError):
    """The forecast data is not on the server (exit code 3)."""


def _key(cycle: datetime, fhr: int) -> str:
    return f"gfs.{cycle:%Y%m%d}/{cycle:%H}/atmos/gfs.t{cycle:%H}z.pgrb2.0p25.f{fhr:03d}"


def url(cycle: datetime, fhr: int) -> str:
    return f"{BUCKET}/{_key(cycle, fhr)}"


def cache_name(cycle: datetime, lead_hours: int) -> str:
    return f"gfs_{cycle:%Y%m%d%H}_apcp_0-{lead_hours}h.grib2"


def _get(u: str, headers: dict | None = None) -> requests.Response:
    last = None
    for attempt in range(RETRIES):
        try:
            r = requests.get(u, headers=headers or {}, timeout=TIMEOUT)
            if r.status_code in (200, 206):
                return r
            last = f"HTTP {r.status_code}"
            if r.status_code in (403, 404):
                break
        except requests.RequestException as exc:
            last = str(exc)
        time.sleep(2 ** attempt)
    raise DataUnavailable(f"{u}: {last}")


def _grib_complete(data: bytes) -> bool:
    """A GRIB2 message starts with 'GRIB' and ends with '7777'."""
    return len(data) > 16 and data[:4] == b"GRIB" and data[-4:] == b"7777"


def find_apcp_range(idx_text: str, lead_hours: int) -> tuple[int, int | None]:
    """Return (start_byte, end_byte_or_None) of the record 'APCP 0-N hour acc fcst'."""
    lines = [ln.split(":") for ln in idx_text.splitlines() if ln.strip()]
    # NOAA labels the same total as '0-12 hour acc fcst' early on and '0-7 day acc fcst' from 24 h on.
    want = {f"0-{lead_hours} hour acc fcst"}
    if lead_hours % 24 == 0:
        want.add(f"0-{lead_hours // 24} day acc fcst")
    for i, f in enumerate(lines):
        if len(f) > 5 and f[3] == "APCP" and f[4] == "surface" and f[5] in want:
            start = int(f[1])
            end = int(lines[i + 1][1]) - 1 if i + 1 < len(lines) else None
            return start, end
    raise DataUnavailable(f"index has no record 'APCP surface' for {sorted(want)}")


def cycle_available(cycle: datetime, lead_hours: int) -> bool:
    try:
        r = requests.head(url(cycle, lead_hours) + ".idx", timeout=TIMEOUT)
        return r.status_code == 200
    except requests.RequestException:
        return False


def latest_cycle(lead_hours: int, now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    c = now.replace(minute=0, second=0, microsecond=0)
    c = c.replace(hour=(c.hour // 6) * 6)
    for _ in range(12):  # look back 3 days
        if cycle_available(c, lead_hours):
            return c
        c -= timedelta(hours=6)
    raise DataUnavailable("no GFS cycle with this lead time was found in the last 3 days")


def fetch_apcp(cycle: datetime, lead_hours: int, cache_dir: Path) -> tuple[Path, dict]:
    """Download one APCP record. Return (grib path, source info). Reuses the cache."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / cache_name(cycle, lead_hours)
    src = url(cycle, lead_hours)
    if path.exists() and not _grib_complete(path.read_bytes()):
        path.unlink()  # a damaged cache file is never reused
    if not path.exists():
        idx = _get(src + ".idx").text
        start, end = find_apcp_range(idx, lead_hours)
        rng = f"bytes={start}-{end}" if end is not None else f"bytes={start}-"
        data = _get(src, {"Range": rng}).content
        if not _grib_complete(data):
            raise DataUnavailable(f"{src}: downloaded bytes are not a complete GRIB message")
        if end is not None and len(data) != end - start + 1:
            raise DataUnavailable(f"{src}: expected {end - start + 1} bytes, got {len(data)}")
        tmp = path.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.rename(path)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    return path, {"name": "NOAA GFS 0.25 (AWS Open Data)", "url": src, "variable": f"APCP 0-{lead_hours} hour acc", "grib_sha256": sha}
