"""Second forecast source (NOMADS) and the order in which sources are tried."""
from datetime import datetime, timezone

import eccodes
import pytest

from rainmap import cli, geo, params as P, sources
from rainmap.sources import gfs_nomads
from rainmap.sources.gfs_aws import DataUnavailable

FIX = geo.ASSETS / "fixtures" / "gfs_2025112418_apcp_0-168h.grib2"


def _two_message_answer(step_first="162-168") -> bytes:
    """Build what NOMADS sends: the last-6-hours record first, the total second."""
    with open(FIX, "rb") as f:
        h = eccodes.codes_grib_new_from_file(f)
    try:
        total = eccodes.codes_get_message(h)
        short = eccodes.codes_clone(h)
        eccodes.codes_set(short, "stepRange", step_first)
        six = eccodes.codes_get_message(short)
        eccodes.codes_release(short)
    finally:
        eccodes.codes_release(h)
    return six + total


def test_total_is_chosen_by_step_range_not_by_position():
    ans = _two_message_answer()
    msg = gfs_nomads.select_total(ans, 168)
    h = eccodes.codes_new_from_message(msg)
    try:
        assert eccodes.codes_get(h, "stepRange") == "0-168"
    finally:
        eccodes.codes_release(h)
    assert msg != ans[: len(msg)], "the first message (6 hours) must not be the one returned"


def test_answer_without_the_total_stops():
    only_six = _two_message_answer()[: len(_two_message_answer()) // 2]
    with pytest.raises(DataUnavailable) as e:
        gfs_nomads.select_total(only_six, 168)
    assert "0-168" in str(e.value)


class _Fake:
    def __init__(self, name, fail=None):
        self.NAME, self.fail, self.calls = name, fail, 0

    def latest_cycle(self, lead):
        return datetime(2026, 12, 5, 6, tzinfo=timezone.utc)

    def fetch_apcp(self, cycle, lead, cache):
        self.calls += 1
        if self.fail:
            raise DataUnavailable(self.fail)
        return FIX, {"id": self.NAME, "url": "x"}


def _patch(monkeypatch, aws, nomads):
    monkeypatch.setattr(sources, "SOURCES", {"aws": aws, "nomads": nomads})


def test_first_source_answers_no_attempts(monkeypatch, tmp_path):
    a, n = _Fake("aws"), _Fake("nomads")
    _patch(monkeypatch, a, n)
    cyc, path, info, att = sources.fetch("latest", 168, tmp_path, "auto", P.parse_cycle)
    assert info["id"] == "aws" and att == [] and n.calls == 0


def test_fallback_is_used_and_recorded(monkeypatch, tmp_path):
    a, n = _Fake("aws", fail="HTTP 503"), _Fake("nomads")
    _patch(monkeypatch, a, n)
    cyc, path, info, att = sources.fetch("latest", 168, tmp_path, "auto", P.parse_cycle)
    assert info["id"] == "nomads"
    assert att == [{"source": "aws", "error": "HTTP 503"}]
    warn = list(cli._source_warnings(info, att))
    assert warn and warn[0].startswith("source_fallback: aws failed (HTTP 503); used nomads")


def test_all_fail_reports_every_reason(monkeypatch, tmp_path):
    _patch(monkeypatch, _Fake("aws", fail="HTTP 403"), _Fake("nomads", fail="timeout"))
    with pytest.raises(DataUnavailable) as e:
        sources.fetch("latest", 168, tmp_path, "auto", P.parse_cycle)
    assert "aws: HTTP 403" in str(e.value) and "nomads: timeout" in str(e.value)


def test_named_source_is_the_only_one_tried(monkeypatch, tmp_path):
    a, n = _Fake("aws"), _Fake("nomads", fail="gone")
    _patch(monkeypatch, a, n)
    with pytest.raises(DataUnavailable):
        sources.fetch("latest", 168, tmp_path, "nomads", P.parse_cycle)
    assert a.calls == 0


def test_network_error_is_reported_as_the_cause_not_as_no_cycle(monkeypatch):
    import requests
    from rainmap.sources import gfs_aws

    def boom(*a, **k):
        raise requests.ConnectionError("name resolution failed")

    monkeypatch.setattr(requests, "head", boom)
    for mod in (gfs_aws, gfs_nomads):
        with pytest.raises(DataUnavailable) as e:
            mod.latest_cycle(168)
        assert "ConnectionError" in str(e.value) and "no GFS cycle" not in str(e.value)


def test_missing_cycle_is_403_or_404_only(monkeypatch):
    import requests
    from rainmap.sources import gfs_aws

    class R:
        def __init__(self, c): self.status_code = c

    for code, expect in ((200, True), (404, False), (403, False)):
        monkeypatch.setattr(requests, "head", lambda *a, _c=code, **k: R(_c))
        assert gfs_aws.head_status("u") is expect
    monkeypatch.setattr(requests, "head", lambda *a, **k: R(503))
    with pytest.raises(DataUnavailable) as e:
        gfs_aws.head_status("u")
    assert "503" in str(e.value)


def test_cache_names_differ_by_source():
    from rainmap.sources import gfs_aws
    c = datetime(2026, 12, 5, 6, tzinfo=timezone.utc)
    assert gfs_aws.cache_name(c, 168) != gfs_nomads.cache_name(c, 168)
