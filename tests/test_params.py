import pytest

from rainmap import params as P


def test_valid():
    p = P.validate("mt", "SOY", "7", "latest")
    assert (p.region, p.crop, p.days, p.lead_hours) == ("MT", "soy", 7, 168)


@pytest.mark.parametrize("region,crop,days,cycle,word", [
    ("XX", "soy", 7, "latest", "region"),
    ("MT", "wheat", 7, "latest", "crop"),
    ("MT", "soy", 0, "latest", "days"),
    ("MT", "soy", 17, "latest", "days"),
    ("MT", "soy", "abc", "latest", "days"),
    ("MT", "soy", 7, "yesterday", "cycle"),
    ("MT", "soy", 7, "2026-12-04T05", "cycle"),
    ("MT", "soy", 7, "2026-13-04T06", "cycle"),
])
def test_refused_with_fix_line(region, crop, days, cycle, word):
    with pytest.raises(P.ParamError) as e:
        P.validate(region, crop, days, cycle)
    assert str(e.value).startswith(word + ":")
    assert "Fix:" in str(e.value)


def test_map_and_scale_are_checked():
    assert P.validate("MT", "soy", 7, "latest", "anomaly", "mm").scale == "mm"
    for kind, scale, word in (("rainbow", "percent", "map"), ("anomaly", "ratio", "scale")):
        with pytest.raises(P.ParamError) as e:
            P.validate("MT", "soy", 7, "latest", kind, scale)
        assert str(e.value).startswith(word + ":") and "Fix:" in str(e.value)


def test_schema_matches_rules():
    s = P.schema()
    assert s["days"]["max"] == P.MAX_DAYS and "BR" in s["region"]["allowed"]
