"""PNG and GeoTIFF output. matplotlib only. Neutral footer: no brand."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

LEVELS = [0, 5, 10, 25, 50, 75, 100, 150, 200, 250, 300]
COLORS = ["#ffffff", "#e3f2fd", "#bbe3fa", "#90d2f6", "#64c1f2", "#38b6ee",
          "#1aa3e6", "#0090d6", "#0079c1", "#00609f"]
CROP_LABEL = {"all": "TODAS AS ÁREAS", "soy": "SOJA"}


def write_geotiff(path: Path, grid: dict) -> None:
    import rasterio
    from rasterio.transform import from_origin

    lat, lon = grid["lat"], grid["lon"]
    dx = float(lon[1] - lon[0])
    dy = float(lat[0] - lat[1])
    tr = from_origin(float(lon[0] - dx / 2), float(lat[0] + dy / 2), dx, dy)
    with rasterio.open(path, "w", driver="GTiff", height=len(lat), width=len(lon), count=1,
                       dtype="float32", crs="EPSG:4326", transform=tr, nodata=np.nan,
                       compress="deflate") as dst:
        dst.write(grid["values"], 1)
        dst.update_tags(units="mm", description="Forecast accumulated precipitation")


def write_png(path: Path, grid: dict, region: str, crop: str, days: int, cycle: datetime,
              all_rings: list[np.ndarray], region_rings: list[np.ndarray], credit: str | None = None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from matplotlib.colors import BoundaryNorm, ListedColormap

    cmap = ListedColormap(COLORS)
    cmap.set_over("#003d6b")
    cmap.set_bad((0, 0, 0, 0))
    norm = BoundaryNorm(LEVELS, cmap.N)
    lat, lon = grid["lat"], grid["lon"]
    ext = [lon[0], lon[-1], lat[-1], lat[0]]

    fig = plt.figure(figsize=(8, 10), facecolor="#111111")
    ax = fig.add_axes([0.04, 0.14, 0.92, 0.70], facecolor="#111111")
    im = ax.imshow(np.ma.masked_invalid(grid["values"]), extent=ext, origin="upper",
                   cmap=cmap, norm=norm, interpolation="nearest")
    ax.add_collection(LineCollection([r for r in all_rings], colors="#555555", linewidths=0.4))
    ax.add_collection(LineCollection([r for r in region_rings], colors="white", linewidths=1.2))
    ax.set_xlim(ext[0], ext[1])
    ax.set_ylim(ext[2], ext[3])
    ax.set_aspect("equal")
    ax.axis("off")

    end = cycle + timedelta(hours=days * 24)
    fig.text(0.5, 0.94, f"PREVISÃO DE CHUVA - {CROP_LABEL[crop]}", color="white", ha="center", fontsize=20, fontweight="bold")
    fig.text(0.5, 0.905, f"{region} | {days}d acum. | {cycle:%d/%m/%Y} a {end:%d/%m/%Y} (GFS {cycle:%d/%m %Hz})",
             color="#aaaaaa", ha="center", fontsize=12)
    fig.text(0.5, 0.88, "Previsão NOAA/GFS (acumulado em mm)", color="#888888", ha="center", fontsize=10, style="italic")
    cax = fig.add_axes([0.1, 0.075, 0.8, 0.02])
    cb = fig.colorbar(im, cax=cax, orientation="horizontal", extend="max", ticks=LEVELS)
    cb.ax.tick_params(colors="#aaaaaa", labelsize=9)
    cb.outline.set_edgecolor("#555555")
    fig.text(0.5, 0.035, "Precipitação acumulada (mm) | Fonte: NOAA GFS via AWS Open Data", color="#888888", ha="center", fontsize=9)
    if credit:
        fig.text(0.5, 0.012, credit, color="#777777", ha="center", fontsize=8)
    fig.savefig(path, dpi=110, facecolor=fig.get_facecolor())
    plt.close(fig)
