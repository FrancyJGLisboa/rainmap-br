"""Forecast sources, tried in order. A failure of one source never ends the run while another source can answer.

The manifest records which source ran, which ones failed, and why. Nothing is hidden.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from . import gfs_aws, gfs_nomads
from .gfs_aws import DataUnavailable

SOURCES = {gfs_aws.NAME: gfs_aws, gfs_nomads.NAME: gfs_nomads}
ORDER = [gfs_aws.NAME, gfs_nomads.NAME]
CHOICES = ["auto", *ORDER]


def fetch(cycle_spec: str, lead_hours: int, cache_dir: Path, source: str = "auto",
          parse_cycle=None) -> tuple[datetime, Path, dict, list[dict]]:
    """Return (cycle, grib path, source info, failed attempts).

    cycle_spec is 'latest' or an explicit cycle (parse_cycle turns the text into a datetime).
    source 'auto' tries every source in ORDER. A named source is the only one tried.
    """
    names = ORDER if source == "auto" else [source]
    attempts: list[dict] = []
    for name in names:
        mod = SOURCES[name]
        try:
            cycle = mod.latest_cycle(lead_hours) if cycle_spec == "latest" else parse_cycle(cycle_spec)
            path, info = mod.fetch_apcp(cycle, lead_hours, cache_dir)
            return cycle, path, info, attempts
        except DataUnavailable as exc:
            attempts.append({"source": name, "error": str(exc)})
    detail = "; ".join(f"{a['source']}: {a['error']}" for a in attempts)
    raise DataUnavailable(f"no source could supply the forecast ({detail})")
