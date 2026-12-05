"""Geometry helpers. numpy only for the math. No geopandas, no cartopy."""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
from matplotlib.path import Path as MPath

# Data files ship inside the package, so a pip or uv install from git also finds them.
# Set RAINMAP_DATA to use another folder (same layout).
ASSETS = Path(os.environ.get("RAINMAP_DATA") or Path(__file__).resolve().parent / "data")
BOUNDARIES = ASSETS / "boundaries" / "br_uf.geojson"


class AssetMissing(RuntimeError):
    """A required data file is not in the repository (exit code 4)."""


def load_boundaries(path: Path = BOUNDARIES) -> dict[str, list[np.ndarray]]:
    """Return {UF: [exterior rings as (n,2) lon/lat arrays]}."""
    if not path.exists():
        raise AssetMissing(f"{path} is missing. Fix: reinstall the package, or run 'python tools/build_boundaries.py'.")
    gj = json.loads(path.read_text())
    out: dict[str, list[np.ndarray]] = {}
    for f in gj["features"]:
        g = f["geometry"]
        polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        out[f["properties"]["uf"]] = [np.asarray(p[0], dtype="float64") for p in polys]
    return out


def region_rings(region: str, boundaries: dict) -> list[np.ndarray]:
    if region == "BR":
        return [r for rings in boundaries.values() for r in rings]
    return boundaries[region]


def bbox(rings: list[np.ndarray], pad: float = 0.0) -> tuple[float, float, float, float]:
    xs = np.concatenate([r[:, 0] for r in rings])
    ys = np.concatenate([r[:, 1] for r in rings])
    return float(xs.min() - pad), float(ys.min() - pad), float(xs.max() + pad), float(ys.max() + pad)


def inside(rings: list[np.ndarray], lon: np.ndarray, lat: np.ndarray) -> np.ndarray:
    """Boolean grid (len(lat), len(lon)): True where the cell centre is inside any ring."""
    gx, gy = np.meshgrid(lon, lat)
    pts = np.column_stack([gx.ravel(), gy.ravel()])
    res = np.zeros(len(pts), dtype=bool)
    for r in rings:
        x0, y0 = r.min(axis=0)
        x1, y1 = r.max(axis=0)
        cand = (pts[:, 0] >= x0) & (pts[:, 0] <= x1) & (pts[:, 1] >= y0) & (pts[:, 1] <= y1) & ~res
        if cand.any():
            res[cand] = MPath(r).contains_points(pts[cand])
    return res.reshape(gx.shape)


def regrid_bilinear(src_lat: np.ndarray, src_lon: np.ndarray, data: np.ndarray,
                    dst_lat: np.ndarray, dst_lon: np.ndarray) -> np.ndarray:
    """Separable bilinear interpolation. Source axes must be strictly increasing."""
    if not (np.all(np.diff(src_lat) > 0) and np.all(np.diff(src_lon) > 0)):
        raise ValueError("source axes must increase")

    def weights(src, dst):
        i = np.clip(np.searchsorted(src, dst) - 1, 0, len(src) - 2)
        t = np.clip((dst - src[i]) / (src[i + 1] - src[i]), 0.0, 1.0)
        return i, t

    iy, ty = weights(src_lat, dst_lat)
    ix, tx = weights(src_lon, dst_lon)
    rows = data[iy] * (1 - ty)[:, None] + data[iy + 1] * ty[:, None]
    return rows[:, ix] * (1 - tx)[None, :] + rows[:, ix + 1] * tx[None, :]
