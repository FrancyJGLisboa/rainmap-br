import pytest

from rainmap.sources import gfs_aws

# Real index lines copied from NOAA (GFS 2026-12-04 06z). NOAA changes the label from hours to days at 24 h.
IDX_F012 = """595:418753000:d=2026120406:ACPCP:surface:6-12 hour acc fcst:
596:419115412:d=2026120406:APCP:surface:6-12 hour acc fcst:
597:419478459:d=2026120406:APCP:surface:0-12 hour acc fcst:
598:419841000:d=2026120406:ACPCP:surface:0-12 hour acc fcst:
"""
IDX_F168 = """700:500000000:d=2026120406:APCP:surface:162-168 hour acc fcst:
701:500400000:d=2026120406:APCP:surface:0-7 day acc fcst:
702:500800000:d=2026120406:ACPCP:surface:0-7 day acc fcst:
"""


def test_hour_label():
    assert gfs_aws.find_apcp_range(IDX_F012, 12) == (419478459, 419840999)


def test_day_label():
    assert gfs_aws.find_apcp_range(IDX_F168, 168) == (500400000, 500799999)


def test_missing_record_is_data_unavailable():
    with pytest.raises(gfs_aws.DataUnavailable):
        gfs_aws.find_apcp_range(IDX_F168, 120)
