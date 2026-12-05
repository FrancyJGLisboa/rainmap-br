"""Observed normal for anomaly maps (--normal obs): MERGE daily rain, CPTEC/INPE, mean over 25 years.

The data file is made once by tools/build_obs_normal.py. It holds the mean DAILY rain for each calendar day on the 0.25 degree
GFS lattice. A normal for N days is the sum of the daily normals that the forecast window covers (the mean of a sum is the sum
of the means), so one file serves every --days value.

A MERGE day is the 24 hours that end at 12 UTC. The forecast window starts at the cycle hour. Each MERGE day therefore counts
with the part of it that lies inside the window (a weight from 0 to 1). The weights add up to exactly N days.

Limit: observed rain does not carry the GFS wet or dry bias. A forecast with a wet bias will look wetter than normal here.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

from . import geo, pipeline
from .climatology import BaselineError

DEFAULT = geo.ASSETS / "normals" / "merge_daily_0p25_2001-2025.npz"
NO_DATA = 65535
_CACHE: dict = {}
CAVEAT = ("Observed rain (MERGE). The GFS wet or dry bias is NOT removed: a forecast with a wet bias looks wetter than normal.")


def slot(d: date) -> int:
    """Calendar slot 0..365, always counted in a leap year. Same rule as the build tool."""
    return (date(2000, d.month, d.day) - date(2000, 1, 1)).days


def load(path: Path | None = None) -> dict:
    path = Path(path or DEFAULT)
    if not path.exists():
        raise geo.AssetMissing(f"{path} is missing. Fix: build it with tools/build_obs_normal.py (about 50 minutes), or use --normal gfs.")
    key = str(path)
    if key not in _CACHE:
        z = np.load(path, allow_pickle=False)
        mm = z["mm100"].astype("float64") / 100.0
        mm[z["mm100"] == NO_DATA] = np.nan
        _CACHE[key] = {"lat": z["lat"].astype("float64"), "lon": z["lon"].astype("float64"), "mm": mm,
                       "meta": json.loads(str(z["meta"])), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    return _CACHE[key]


def window_weights(cycle: datetime, lead_hours: int) -> dict[date, float]:
    """Weight of each MERGE day (24 h ending 12 UTC) inside the forecast window. The weights sum to lead_hours / 24."""
    start = cycle.hour / 24.0
    end = start + lead_hours / 24.0
    base = date(cycle.year, cycle.month, cycle.day)
    out = {}
    for j in range(math.floor(start) - 1, math.ceil(end) + 2):
        w = min(j + 0.5, end) - max(j - 0.5, start)
        if w > 1e-12:
            out[base + timedelta(days=j)] = w
    return out


def build(cycle: datetime, lead_hours: int, box: tuple[float, float, float, float], path: Path | None = None) -> dict:
    """Same return shape as climatology.build: {'lat','lon','mean','meta'} on the forecast lattice, cut to the region box."""
    ds = load(path)
    x0, y0, x1, y1 = box
    pad = pipeline.PAD
    if y0 - pad < ds["lat"].min() or y1 + pad > ds["lat"].max() or x0 - pad < ds["lon"].min() or x1 + pad > ds["lon"].max():
        raise BaselineError(f"the region {box} is outside the area of the observed normal "
                            f"(lat {ds['lat'].min()}..{ds['lat'].max()}, lon {ds['lon'].min()}..{ds['lon'].max()})")
    sy, sx = pipeline.crop_indices(ds["lat"], ds["lon"], box)
    weights = window_weights(cycle, lead_hours)
    total = np.zeros((int(sy.sum()), int(sx.sum())))
    for d, w in weights.items():
        total += w * ds["mm"][slot(d)][np.ix_(sy, sx)]
    m = ds["meta"]
    meta = {"kind": "obs", "dataset": m["dataset"], "years": m["years"], "smoothing": m["smoothing"],
            "n_missing_days": m["n_missing_days"], "asset_sha256": ds["sha256"], "citation": m["citation"],
            "window_weights": {f"{d:%Y-%m-%d}": round(w, 6) for d, w in sorted(weights.items())},
            "caveat": CAVEAT}
    return {"lat": ds["lat"][sy], "lon": ds["lon"][sx], "mean": total, "meta": meta}
