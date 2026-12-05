"""The normal for anomaly maps. No network: fetch and read are replaced."""
from datetime import datetime, timezone

import numpy as np
import pytest

from rainmap import climatology as C, geo, pipeline
from rainmap.sources.gfs_aws import CorruptRecord, DataUnavailable

FIX = geo.ASSETS / "fixtures" / "gfs_2025112418_apcp_0-168h.grib2"
T = datetime(2026, 12, 5, 6, tzinfo=timezone.utc)


def test_baseline_uses_past_years_only_and_15_days_per_year():
    cyc = C.baseline_cycles(T)
    assert len(cyc) == 5 * 15                      # 2021..2025
    assert all(c.year < T.year for c in cyc) and all(c.hour == 0 for c in cyc)
    assert min(c.year for c in cyc) == 2021


def test_days_before_the_archive_start_are_left_out():
    cyc = C.baseline_cycles(datetime(2022, 3, 25, 6, tzinfo=timezone.utc))
    assert all(c.date() >= C.ARCHIVE_START for c in cyc)
    assert len(cyc) == 10                          # 2021-03-23 .. 2021-04-01


def test_target_in_the_first_year_has_no_baseline():
    assert C.baseline_cycles(datetime(2021, 6, 1, tzinfo=timezone.utc)) == []


def test_29_february_target_is_handled():
    cyc = C.baseline_cycles(datetime(2024, 2, 29, 0, tzinfo=timezone.utc))
    # 2021 is left out (its window ends before the archive starts). 2022 and 2023 are centred on 28 February.
    assert len(cyc) == 30 and {c.year for c in cyc} == {2022, 2023}


_CACHE = {}


def _read(scale=1.0):
    def read(path):
        if "g" not in _CACHE:
            _CACHE["g"] = pipeline.read_grib(FIX)
        lat, lon, val, meta = _CACHE["g"]
        return lat, lon, val * scale, meta
    return read


def _fetch_ok(c, lead, cache):
    return FIX, {"grib_sha256": f"sha-{c:%Y%m%d}"}


BOX = (-61.0, -18.0, -50.0, -7.0)


def test_mean_of_equal_files_is_that_file(tmp_path):
    b = C.build(T, 168, BOX, tmp_path, fetch=_fetch_ok, read=_read())
    lat, lon, val, _ = pipeline.read_grib(FIX)
    sy, sx = pipeline.crop_indices(lat, lon, BOX)
    assert np.allclose(b["mean"], val[np.ix_(sy, sx)])
    assert b["meta"]["n_samples"] == 75 and b["meta"]["years"] == [2021, 2022, 2023, 2024, 2025]
    assert "Not a 30-year" in b["meta"]["caveat"]


def test_absent_and_corrupt_are_counted_not_hidden(tmp_path):
    def fetch(c, lead, cache):
        if c.year == 2022 and c.month == 11 and c.day == 30:
            raise CorruptRecord("bad range")
        if c.year == 2023 and c.day == 1:
            raise DataUnavailable("https://x: HTTP 404")
        return _fetch_ok(c, lead, cache)

    m = C.build(T, 168, BOX, tmp_path, fetch=fetch, read=_read())["meta"]
    assert m["n_corrupt"] == 1 and m["corrupt_dates"] == ["2022-11-30"]
    assert m["n_absent"] == 1 and m["n_samples"] == 73


def test_a_network_error_is_not_treated_as_absent(tmp_path):
    def fetch(c, lead, cache):
        raise DataUnavailable("https://x: ConnectionError: boom")

    with pytest.raises(C.BaselineError) as e:
        C.build(T, 168, BOX, tmp_path, fetch=fetch, read=_read())
    assert "ConnectionError" in str(e.value)


def test_too_few_samples_stop(tmp_path):
    def fetch(c, lead, cache):
        if c.year != 2021:
            raise DataUnavailable("https://x: HTTP 404")
        return _fetch_ok(c, lead, cache)

    with pytest.raises(C.BaselineError) as e:
        C.build(T, 168, BOX, tmp_path, fetch=fetch, read=_read())
    assert "need 30" in str(e.value)


def test_wrong_step_range_in_a_baseline_file_stops(tmp_path):
    def read(path):
        lat, lon, val, meta = pipeline.read_grib(FIX)
        return lat, lon, val, {**meta, "stepRange": "162-168"}

    with pytest.raises(C.BaselineError):
        C.build(T, 168, BOX, tmp_path, fetch=_fetch_ok, read=read)


# ---- anomaly arithmetic ----
def _grid(scale, base_factor, days=7):
    rings = geo.region_rings("MT", geo.load_boundaries())
    b = C.build(T, 168, geo.bbox(rings), "unused", fetch=_fetch_ok, read=_read(base_factor))
    return pipeline.build_grid(FIX, rings, None, baseline=b, scale=scale, days=days)


def test_normal_equal_to_forecast_gives_zero():
    g = _grid("percent", 1.0)
    assert np.nanmax(np.abs(g["values"])) < 1e-4
    assert pipeline.stats(g)["share_wetter_than_normal"] == 0.0


def test_normal_twice_the_forecast_gives_minus_50_percent():
    g = _grid("percent", 2.0)
    assert np.allclose(g["values"][g["valid"]], -50.0, atol=1e-3)


def test_mm_scale_is_forecast_minus_normal():
    g = _grid("mm", 2.0)
    v = g["valid"]
    assert np.allclose(g["values"][v], g["forecast"][v] - g["normal"][v], atol=1e-3)
    assert np.allclose(g["values"][v], -g["forecast"][v], atol=1e-3)


def test_percent_is_blank_where_the_normal_is_tiny_and_says_so():
    g = _grid("percent", 0.01)                     # normal ~ 1% of the forecast: below 3.5 mm nearly everywhere
    assert any(w.startswith("percent_undefined:") for w in g["warnings"])
    assert np.isnan(g["values"][g["in_region"]]).all() or g["valid"].sum() < g["in_region"].sum()


def test_baseline_on_another_grid_stops():
    rings = geo.region_rings("MT", geo.load_boundaries())
    b = C.build(T, 168, geo.bbox(rings), "unused", fetch=_fetch_ok, read=_read())
    b["lat"] = b["lat"] + 0.01
    with pytest.raises(pipeline.GridError):
        pipeline.build_grid(FIX, rings, None, baseline=b)
