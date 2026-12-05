"""Point 2: a gap or a wrong input must stop the run or show in the manifest. Never silent."""
import json

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from rainmap import cli, geo, pipeline
from rainmap.sources import gfs_aws

FIX = geo.ASSETS / "fixtures" / "gfs_2025112418_apcp_0-168h.grib2"


def _mask(tmp_path, left, top, nx=60, ny=60, step=0.1, nodata=None, fill=100):
    p = tmp_path / "m.tif"
    kw = {"nodata": nodata} if nodata is not None else {}
    with rasterio.open(p, "w", driver="GTiff", height=ny, width=nx, count=1, dtype="uint8", crs="EPSG:4326",
                       transform=from_origin(left, top, step, step), **kw) as d:
        d.write(np.full((ny, nx), fill, dtype="uint8"), 1)
    return p


def test_mask_that_misses_part_of_the_region_gives_a_warning(tmp_path):
    rings = geo.region_rings("MT", geo.load_boundaries())
    p = _mask(tmp_path, left=-62.0, top=-8.0)       # covers only part of MT
    grid = pipeline.build_grid(FIX, rings, p)
    assert any(w.startswith("mask_gap:") for w in grid["warnings"])


def test_full_cover_gives_no_warning(tmp_path):
    rings = geo.region_rings("MT", geo.load_boundaries())
    p = _mask(tmp_path, left=-70.0, top=-5.0, nx=400, ny=300)
    assert pipeline.build_grid(FIX, rings, p)["warnings"] == []


def test_nodata_is_never_crop(tmp_path):
    rings = geo.region_rings("MT", geo.load_boundaries())
    p = _mask(tmp_path, left=-70.0, top=-5.0, nx=400, ny=300, nodata=255, fill=255)
    assert pipeline.stats(pipeline.build_grid(FIX, rings, p))["cells_with_data"] == 0


def test_grib_that_does_not_cover_region_stops(tmp_path, monkeypatch):
    lat = np.arange(-10.0, 0.0, 0.25)
    lon = np.arange(-60.0, -50.0, 0.25)
    meta = {"shortName": "tp", "stepRange": "0-168", "units": "kg m**-2"}
    monkeypatch.setattr(pipeline, "read_grib", lambda p: (lat, lon, np.ones((len(lat), len(lon))), meta))
    with pytest.raises(pipeline.GridError):
        pipeline.build_grid(tmp_path / "x", geo.region_rings("MT", geo.load_boundaries()), None)


def test_wrong_units_stop(monkeypatch):
    import eccodes
    real = eccodes.codes_get

    def fake(h, key, *a, **k):
        return "m" if key == "units" else real(h, key, *a, **k)

    monkeypatch.setattr(eccodes, "codes_get", fake)
    with pytest.raises(pipeline.GridError):
        pipeline.read_grib(FIX)


def test_damaged_cache_is_not_reused(tmp_path, monkeypatch):
    from datetime import datetime, timezone

    cyc = datetime(2025, 11, 24, 18, tzinfo=timezone.utc)
    bad = tmp_path / gfs_aws.cache_name(cyc, 168)
    bad.write_bytes(b"GRIB" + b"\x00" * 100)        # no '7777' trailer: truncated
    good = FIX.read_bytes()
    calls = []

    def fake_get(u, headers=None):
        calls.append(u)

        class R:
            text = "1:0:d=2025112418:APCP:surface:0-7 day acc fcst:\n2:%d:d=2025112418:ACPCP:surface:0-7 day acc fcst:\n" % len(good)
            content = good
        return R()

    monkeypatch.setattr(gfs_aws, "_get", fake_get)
    path, _ = gfs_aws.fetch_apcp(cyc, 168, tmp_path)
    assert calls, "a damaged cache file must trigger a new download"
    assert path.read_bytes()[-4:] == b"7777"


def test_unexpected_error_has_exit_code_1(monkeypatch, capsys):
    monkeypatch.setattr(cli, "_run", lambda a: (_ for _ in ()).throw(KeyError("boom")))
    assert cli.main(["run", "--region", "MT", "--days", "7"]) == 1
    assert "unexpected" in capsys.readouterr().err


def test_manifest_records_warnings_and_environment(tmp_path):
    from rainmap import manifest
    m = tmp_path / "m.json"
    manifest.write(m, params={}, source={}, assets={}, stats={}, warnings=["mask_gap: 4 of 10"], outputs={})
    doc = json.loads(m.read_text())
    assert doc["deterministic"]["status"] == "ok_with_warnings"
    assert doc["environment"]["python"] and "numpy" in doc["environment"]["packages"]
