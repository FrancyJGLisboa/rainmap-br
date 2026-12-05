"""Observed normal (--normal obs). Uses a small made-up normal file. No network."""
import importlib.util
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest

from rainmap import cli, geo, normals, params as P, pipeline
from rainmap.climatology import BaselineError

spec = importlib.util.spec_from_file_location("bon", Path(__file__).parents[1] / "tools" / "build_obs_normal.py")
bon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bon)

FIX = geo.ASSETS / "fixtures" / "gfs_2025112418_apcp_0-168h.grib2"


def _asset(tmp_path, per_slot=lambda s: 2.0, years=(2001, 2025)):
    """A normal file on the real lattice. Daily normal for slot s is per_slot(s) mm."""
    mm = np.zeros((366, len(bon.LAT), len(bon.LON)))
    for s in range(366):
        mm[s] = per_slot(s)
    q = np.clip(np.rint(mm * 100), 0, 65534).astype("uint16")
    meta = {"dataset": "test", "years": list(years), "smoothing": "x", "n_missing_days": 3, "citation": "c"}
    p = tmp_path / "n.npz"
    np.savez_compressed(p, lat=bon.LAT, lon=bon.LON, mm100=q, meta=np.array(json.dumps(meta)))
    normals._CACHE.clear()
    return p


def test_weights_for_cycle_00z_half_on_each_end():
    c = datetime(2026, 12, 5, 0, tzinfo=timezone.utc)
    w = normals.window_weights(c, 168)
    assert w[date(2026, 12, 5)] == pytest.approx(0.5) and w[date(2026, 12, 12)] == pytest.approx(0.5)
    assert all(w[date(2026, 12, 5) + timedelta(days=k)] == pytest.approx(1.0) for k in range(1, 7))
    assert sum(w.values()) == pytest.approx(7.0)


def test_weights_for_cycle_12z_are_whole_days():
    w = normals.window_weights(datetime(2026, 12, 5, 12, tzinfo=timezone.utc), 168)
    assert sorted(w) == [date(2026, 12, 5) + timedelta(days=k) for k in range(1, 8)]
    assert all(v == pytest.approx(1.0) for v in w.values())


@pytest.mark.parametrize("hour", [0, 6, 12, 18])
@pytest.mark.parametrize("days", [1, 3, 7, 16])
def test_weights_always_sum_to_the_window_length(hour, days):
    w = normals.window_weights(datetime(2026, 3, 1, hour, tzinfo=timezone.utc), days * 24)
    assert sum(w.values()) == pytest.approx(days)
    assert all(0 < v <= 1.0 + 1e-12 for v in w.values())


def test_constant_daily_normal_gives_n_times_it(tmp_path):
    p = _asset(tmp_path, lambda s: 2.0)
    for days in (1, 7, 16):
        b = normals.build(datetime(2026, 12, 5, 6, tzinfo=timezone.utc), days * 24, (-61, -18, -50, -7), p)
        assert np.allclose(b["mean"], 2.0 * days)


def test_slot_dependent_normal_uses_the_right_days(tmp_path):
    p = _asset(tmp_path, lambda s: 1.0 + 0.01 * s)
    c = datetime(2026, 12, 5, 0, tzinfo=timezone.utc)
    got = normals.build(c, 168, (-61, -18, -50, -7), p)["mean"][0, 0]
    want = sum(w * (1.0 + 0.01 * normals.slot(d)) for d, w in normals.window_weights(c, 168).items())
    assert got == pytest.approx(want, abs=0.02)      # 0.02: the file stores hundredths of a millimetre


def test_slot_counts_29_february_in_a_leap_calendar():
    assert normals.slot(date(2024, 2, 29)) == 59 and normals.slot(date(2023, 3, 1)) == 60 and normals.slot(date(2023, 12, 31)) == 365


def test_baseline_grid_matches_the_forecast_grid_and_anomaly_is_exact(tmp_path):
    p = _asset(tmp_path, lambda s: 5.0)             # 35 mm in 7 days
    rings = geo.region_rings("MT", geo.load_boundaries())
    b = normals.build(datetime(2025, 11, 24, 18, tzinfo=timezone.utc), 168, geo.bbox(rings), p)
    g = pipeline.build_grid(FIX, rings, None, baseline=b, scale="percent", days=7)
    f, n = g["forecast"][g["valid"]], g["normal"][g["valid"]]
    assert np.allclose(n, 35.0, atol=0.02)
    assert np.allclose(g["values"][g["valid"]], 100 * (f - n) / n, atol=1e-3)
    assert pipeline.stats(g)["normal_mm_mean"] == pytest.approx(35.0, abs=0.02)


def test_region_outside_the_normal_stops(tmp_path):
    p = _asset(tmp_path)
    with pytest.raises(BaselineError) as e:
        normals.build(datetime(2026, 12, 5, 6, tzinfo=timezone.utc), 168, (-120.0, 30.0, -110.0, 35.0), p)
    assert "outside the area" in str(e.value)


def test_missing_file_is_asset_missing(tmp_path):
    normals._CACHE.clear()
    with pytest.raises(geo.AssetMissing) as e:
        normals.load(tmp_path / "nope.npz")
    assert "build_obs_normal.py" in str(e.value)


def test_manifest_meta_carries_the_caveat_and_weights(tmp_path):
    p = _asset(tmp_path)
    m = normals.build(datetime(2026, 12, 5, 6, tzinfo=timezone.utc), 168, (-61, -18, -50, -7), p)["meta"]
    assert m["kind"] == "obs" and "NOT removed" in m["caveat"] and len(m["asset_sha256"]) == 64
    assert abs(sum(m["window_weights"].values()) - 7.0) < 1e-4


def test_normal_obs_needs_an_anomaly_map():
    assert P.validate("MT", "soy", 7, "latest", "anomaly", "percent", "obs").normal == "obs"
    with pytest.raises(P.ParamError) as e:
        P.validate("MT", "soy", 7, "latest", "forecast", "percent", "obs")
    assert "Fix:" in str(e.value) and "--map anomaly" in str(e.value)
    with pytest.raises(P.ParamError):
        P.validate("MT", "soy", 7, "latest", "anomaly", "percent", "chirps")


# ---- build tool pieces ----
def test_binning_averages_valid_fine_cells_and_ignores_missing():
    lat = np.arange(-20.05, -19.0, 0.1)
    lon = np.arange(-50.05, -49.0, 0.1)
    v = np.full((len(lat), len(lon)), 4.0)
    v[0, 0] = np.nan
    out = bon.bin_to_lattice(lat, lon, v)
    i = int(np.argmin(abs(bon.LAT - (-19.5)))); j = int(np.argmin(abs(bon.LON - (-49.5))))
    assert out[i, j] == pytest.approx(4.0)
    assert np.isnan(out[0, 0])                       # a lattice cell with no fine cells has no value


def test_smoothing_is_circular_and_weights_by_count(tmp_path, monkeypatch):
    monkeypatch.setattr(bon, "LAT", np.array([0.0])); monkeypatch.setattr(bon, "LON", np.array([0.0]))
    monkeypatch.setattr(bon, "MIN_COUNT", 1)
    sums = np.zeros((366, 1, 1)); counts = np.ones((366, 1, 1), dtype="int32")
    sums[0] = 15.0          # one big value in slot 0 (1 January)
    np.savez_compressed(tmp_path / "year_2001.npz", sums=sums, counts=counts, missing=np.array([]), n_days=366)
    mean, meta = bon.combine(tmp_path, [2001])
    # slot 0 and slot 365 (31 December) both see the big value inside +-7 days: (15 + 14*0) / 15 = 1.0
    assert mean[0, 0, 0] == pytest.approx(1.0) and mean[365, 0, 0] == pytest.approx(1.0)
    assert mean[100, 0, 0] == pytest.approx(0.0)
