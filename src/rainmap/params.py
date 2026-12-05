"""Parameter rules. The code decides. A bad value stops the run with a fix line."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone

UFS = {
    "RO": "11", "AC": "12", "AM": "13", "RR": "14", "PA": "15", "AP": "16", "TO": "17",
    "MA": "21", "PI": "22", "CE": "23", "RN": "24", "PB": "25", "PE": "26", "AL": "27",
    "SE": "28", "BA": "29", "MG": "31", "ES": "32", "RJ": "33", "SP": "35", "PR": "41",
    "SC": "42", "RS": "43", "MS": "50", "MT": "51", "GO": "52", "DF": "53",
}
REGIONS = ["BR"] + sorted(UFS)
CROPS = ["all", "soy"]
MIN_DAYS, MAX_DAYS = 1, 16
CYCLE_HOURS = (0, 6, 12, 18)


class ParamError(ValueError):
    """Raised for an invalid parameter. Message has the form: 'field: problem. Fix: action.'"""


MAPS = ["forecast", "anomaly"]
SCALES = ["percent", "mm"]
NORMALS = ["gfs", "obs"]


@dataclass(frozen=True)
class Params:
    region: str
    crop: str
    days: int
    cycle: str  # "latest" or "YYYY-MM-DDTHH"
    kind: str = "forecast"
    scale: str = "percent"  # used only when kind is anomaly
    normal: str = "gfs"     # used only when kind is anomaly

    @property
    def lead_hours(self) -> int:
        return self.days * 24


def parse_cycle(value: str) -> datetime:
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})T(\d{2})", value)
    if not m:
        raise ParamError(f"cycle: '{value}' has the wrong format. Fix: use YYYY-MM-DDTHH, for example 2026-12-04T06, or 'latest'.")
    y, mo, d, h = map(int, m.groups())
    if h not in CYCLE_HOURS:
        raise ParamError(f"cycle: hour {h:02d} is not a GFS cycle. Fix: use hour 00, 06, 12 or 18.")
    try:
        return datetime(y, mo, d, h, tzinfo=timezone.utc)
    except ValueError as exc:
        raise ParamError(f"cycle: '{value}' is not a real date ({exc}). Fix: use a real UTC date.")


def validate(region: str, crop: str, days, cycle: str, kind: str = "forecast", scale: str = "percent",
             normal: str = "gfs") -> Params:
    region = str(region).upper()
    if region not in REGIONS:
        raise ParamError(f"region: '{region}' is not allowed. Fix: use one of {', '.join(REGIONS)}.")
    crop = str(crop).lower()
    if crop not in CROPS:
        raise ParamError(f"crop: '{crop}' is not allowed. Fix: use one of {', '.join(CROPS)}.")
    try:
        days_i = int(days)
    except (TypeError, ValueError):
        raise ParamError(f"days: '{days}' is not a whole number. Fix: use an integer from {MIN_DAYS} to {MAX_DAYS}.")
    if not (MIN_DAYS <= days_i <= MAX_DAYS):
        raise ParamError(f"days: {days_i} is outside the limit. Fix: use an integer from {MIN_DAYS} to {MAX_DAYS} (GFS forecast limit is 16 days).")
    if cycle != "latest":
        parse_cycle(cycle)
    kind = str(kind).lower()
    if kind not in MAPS:
        raise ParamError(f"map: '{kind}' is not allowed. Fix: use one of {', '.join(MAPS)}.")
    scale = str(scale).lower()
    if scale not in SCALES:
        raise ParamError(f"scale: '{scale}' is not allowed. Fix: use one of {', '.join(SCALES)}.")
    normal = str(normal).lower()
    if normal not in NORMALS:
        raise ParamError(f"normal: '{normal}' is not allowed. Fix: use one of {', '.join(NORMALS)}.")
    if kind == "forecast" and normal != "gfs":
        raise ParamError("normal: --normal obs needs an anomaly map. Fix: add --map anomaly.")
    return Params(region=region, crop=crop, days=days_i, cycle=cycle, kind=kind, scale=scale, normal=normal)


def schema() -> dict:
    """Machine-readable list of every allowed value. Print it with: rainmap schema."""
    return {
        "command": "rainmap run --region REGION --crop CROP --days DAYS --cycle CYCLE [--map MAP] [--scale SCALE] [--normal NORMAL] [--source SOURCE] --out DIR",
        "region": {"allowed": REGIONS, "note": "BR = whole country. Other values are state codes."},
        "crop": {"allowed": CROPS, "note": "all = no crop mask. soy = soybean mask (needs src/rainmap/data/masks/soy.tif)."},
        "days": {"min": MIN_DAYS, "max": MAX_DAYS, "type": "integer"},
        "cycle": {"format": "YYYY-MM-DDTHH (UTC)", "hours": list(CYCLE_HOURS), "special": "latest"},
        "map": {"allowed": MAPS, "default": "forecast", "note": "forecast = rain in mm. anomaly = forecast against the normal (mean of past GFS forecasts, short record)."},
        "scale": {"allowed": SCALES, "default": "percent", "note": "only for --map anomaly. percent is blank where the normal is below 0.5 mm per day."},
        "normal": {"allowed": NORMALS, "default": "gfs", "note": "only for --map anomaly. gfs = mean of past GFS forecasts (about 5 years, same model bias). obs = observed rain, MERGE, 25 years (GFS bias not removed)."},
        "source": {"allowed": ["auto", "aws", "nomads"], "default": "auto", "note": "auto tries aws first, then nomads. nomads keeps about 10 days only."},
        "exit_codes": {"0": "ok (check manifest status and warnings)", "1": "unexpected error", "2": "bad parameter", "3": "data not available", "4": "asset missing", "5": "verify failed"},
    }
