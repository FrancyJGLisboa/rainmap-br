"""NOAA GFS 0.25 degree from NOMADS, the NOAA server itself (no account, no key). Second source.

NOMADS keeps only about 10 days of cycles. An older --cycle fails here with exit code 3.
The filter returns every APCP record of the step. At 24 h and later it returns TWO:
'162-168' (the last 6 hours) and '0-168' (the total). Only the total is correct, so the record is chosen by its step range.
"""
from __future__ import annotations

import hashlib
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import gfs_aws as aws
from .gfs_aws import DataUnavailable

NAME = "nomads"
FILTER = os.environ.get("RAINMAP_NOMADS_FILTER", "https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl")
PROD = os.environ.get("RAINMAP_NOMADS_PROD", "https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod")


def cache_name(cycle: datetime, lead_hours: int) -> str:
    return f"gfs_nomads_{cycle:%Y%m%d%H}_apcp_0-{lead_hours}h.grib2"


def _file(cycle: datetime, fhr: int) -> str:
    return f"gfs.t{cycle:%H}z.pgrb2.0p25.f{fhr:03d}"


def _dir(cycle: datetime) -> str:
    return f"/gfs.{cycle:%Y%m%d}/{cycle:%H}/atmos"


def url(cycle: datetime, lead_hours: int) -> str:
    return f"{FILTER}?dir={_dir(cycle).replace('/', '%2F')}&file={_file(cycle, lead_hours)}&var_APCP=on&lev_surface=on"


def split_messages(data: bytes) -> list[bytes]:
    """Cut a byte string into GRIB2 messages. Bytes 8-16 of each message hold its total length."""
    out, pos = [], 0
    while pos < len(data):
        if data[pos:pos + 4] != b"GRIB":
            raise DataUnavailable("answer contains bytes that are not a GRIB message")
        n = int.from_bytes(data[pos + 8:pos + 16], "big")
        if n < 16 or pos + n > len(data) or data[pos + n - 4:pos + n] != b"7777":
            raise DataUnavailable("a GRIB message in the answer is cut short")
        out.append(data[pos:pos + n])
        pos += n
    return out


def select_total(grib_bytes: bytes, lead_hours: int) -> bytes:
    """Return the one GRIB message whose step range is '0-<lead_hours>'. Stop if it is not there."""
    import eccodes

    found, picked = [], None
    for raw in split_messages(grib_bytes):
        h = eccodes.codes_new_from_message(raw)
        try:
            step = eccodes.codes_get(h, "stepRange")
            short = eccodes.codes_get(h, "shortName")
            found.append(f"{short}:{step}")
            if short == "tp" and step == f"0-{lead_hours}" and picked is None:
                picked = raw
        finally:
            eccodes.codes_release(h)
    if picked is None:
        raise DataUnavailable(f"NOMADS answer has no 'tp 0-{lead_hours}' message (found: {', '.join(found) or 'none'})")
    return picked


def cycle_available(cycle: datetime, lead_hours: int) -> bool:
    return aws.head_status(f"{PROD}/gfs.{cycle:%Y%m%d}/{cycle:%H}/atmos/{_file(cycle, lead_hours)}.idx")


def latest_cycle(lead_hours: int, now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    c = now.replace(minute=0, second=0, microsecond=0)
    c = c.replace(hour=(c.hour // 6) * 6)
    for _ in range(8):  # NOMADS keeps about 10 days. Look back 2 days.
        if cycle_available(c, lead_hours):
            return c
        c -= timedelta(hours=6)
    raise DataUnavailable("NOMADS: no cycle with this lead time in the last 2 days")


def fetch_apcp(cycle: datetime, lead_hours: int, cache_dir: Path) -> tuple[Path, dict]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / cache_name(cycle, lead_hours)
    src = url(cycle, lead_hours)
    if path.exists() and not aws._grib_complete(path.read_bytes()):
        path.unlink()
    if not path.exists():
        data = aws._get(src).content
        if data[:4] != b"GRIB":
            raise DataUnavailable(f"{src}: answer is not a complete GRIB message (NOMADS may be busy or the cycle is gone)")
        msg = select_total(data, lead_hours)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(msg)
        tmp.rename(path)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    return path, {"id": NAME, "name": "NOAA GFS 0.25 (NOMADS)", "url": src, "variable": f"APCP 0-{lead_hours} hour acc", "grib_sha256": sha}
