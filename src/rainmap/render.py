"""PNG and GeoTIFF output. matplotlib only. Neutral footer: no brand."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

LEVELS = [0, 5, 10, 25, 50, 75, 100, 150, 200, 250, 300]
COLORS = ["#ffffff", "#e3f2fd", "#bbe3fa", "#90d2f6", "#64c1f2", "#38b6ee",
          "#1aa3e6", "#0090d6", "#0079c1", "#00609f"]
CROP_LABEL = {"all": "TODAS AS ÁREAS", "soy": "SOJA"}
# Anomaly: dry to wet. The middle bin (white) is "near normal". Under and over colours are the two ends.
ANOM_COLORS = ["#7f3b08", "#b35806", "#e08214", "#fdb863", "#fee0b6", "#f7f7f7", "#d1e5f0", "#92c5de", "#4393c3", "#2166ac", "#053061"]
ANOM_LEVELS = {"percent": [-80, -60, -40, -20, -10, 10, 20, 40, 60, 80],
               "mm": [-100, -50, -25, -10, -5, 5, 10, 25, 50, 100]}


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
        if grid.get("kind") == "anomaly":
            dst.update_tags(units="percent" if grid["scale"] == "percent" else "mm",
                            description="Forecast minus normal (mean of past GFS forecasts)")
        else:
            dst.update_tags(units="mm", description="Forecast accumulated precipitation")


def write_png(path: Path, grid: dict, region: str, crop: str, days: int, cycle: datetime,
              all_rings: list[np.ndarray], region_rings: list[np.ndarray], credit: str | None = None,
              baseline_meta: dict | None = None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from matplotlib.colors import BoundaryNorm, ListedColormap

    anomaly = grid.get("kind") == "anomaly"
    if anomaly:
        levels = ANOM_LEVELS[grid["scale"]]
        cmap = ListedColormap(ANOM_COLORS[1:-1])
        cmap.set_under(ANOM_COLORS[0])
        cmap.set_over(ANOM_COLORS[-1])
        extend = "both"
    else:
        levels = LEVELS
        cmap = ListedColormap(COLORS)
        cmap.set_over("#003d6b")
        extend = "max"
    cmap.set_bad((0, 0, 0, 0))
    norm = BoundaryNorm(levels, cmap.N)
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
    title = "ANOMALIA DE PREVISÃO" if anomaly else "PREVISÃO DE CHUVA"
    fig.text(0.5, 0.94, f"{title} - {CROP_LABEL[crop]}", color="white", ha="center", fontsize=20, fontweight="bold")
    fig.text(0.5, 0.905, f"{region} | {days}d acum. | {cycle:%d/%m/%Y} a {end:%d/%m/%Y} (GFS {cycle:%d/%m %Hz})",
             color="#aaaaaa", ha="center", fontsize=12)
    if anomaly and baseline_meta and baseline_meta.get("kind") == "obs":
        ys = baseline_meta["years"]
        sub = f"Previsão GFS vs média observada MERGE {ys[0]}-{ys[-1]} (±7 dias). O viés do GFS não é removido"
    elif anomaly and baseline_meta:
        ys = baseline_meta["years"]
        sub = (f"Previsão GFS vs média GFS {ys[0]}-{ys[-1]} ({baseline_meta['n_samples']} amostras, ±7 dias). "
               "Histórico curto, não é normal de 30 anos")
    else:
        sub = "Previsão NOAA/GFS (acumulado em mm)"
    fig.text(0.5, 0.88, sub, color="#888888", ha="center", fontsize=9 if anomaly else 10, style="italic")
    cax = fig.add_axes([0.1, 0.075, 0.8, 0.02])
    cb = fig.colorbar(im, cax=cax, orientation="horizontal", extend=extend, ticks=levels)
    cb.ax.tick_params(colors="#aaaaaa", labelsize=9)
    cb.outline.set_edgecolor("#555555")
    if anomaly:
        unit = "%" if grid["scale"] == "percent" else "mm"
        label = f"Anomalia da precipitação prevista ({unit}) | marrom = mais seco que a média, azul = mais úmido"
    else:
        label = "Precipitação acumulada (mm)"
    fig.text(0.5, 0.035, f"{label} | Fonte: NOAA GFS via AWS Open Data", color="#888888", ha="center", fontsize=8.5)
    if credit:
        fig.text(0.5, 0.012, credit, color="#777777", ha="center", fontsize=8)
    fig.savefig(path, dpi=110, facecolor=fig.get_facecolor())
    plt.close(fig)
