from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.errors import ApiError
from app.readings.advanced_astro import (
    AdvancedInput,
    Location,
    annual_profections,
    build_advanced,
    circular_midpoint,
    composite,
    firdaria,
    first_return,
    location_time_midpoint,
    mapped_days,
    solar_altitude,
)
from app.readings.astro import julian_day, signed_delta


def person(year=2000, month=1, day=1, clock="12:00", timezone="UTC"):
    return SimpleNamespace(
        id=uuid4(), name=f"样本 {year}", details={"time_precision": "minute"},
        birth={"year": year, "month": month, "day": day, "birth_time": clock, "timezone": timezone},
    )


def source(profile, latitude=51.5074, longitude=-0.1278):
    return {"profile_id": profile.id, "latitude": latitude, "longitude": longitude}


def build(method, profile, **kwargs):
    kwargs.setdefault("house_system", "equal")
    return build_advanced(AdvancedInput(method=method, first=source(profile), **kwargs), [profile])


@pytest.mark.parametrize(
    ("first", "second", "midpoint", "tie"),
    [(350, 10, 0, False), (359, 1, 0, False), (0, 180, 90, True), (271, 91, 1, True), (23, 31, 27, False)],
)
def test_midpoint_directions(first, second, midpoint, tie):
    assert circular_midpoint(first, second) == circular_midpoint(second, first) == (midpoint, tie)


def test_composite_keeps_member_order_independent_and_exposes_ambiguous_houses():
    a, b = person(), person(2001, 1, 20)
    options = {
        "method": "composite", "first": source(a), "second": source(b), "house_system": "equal",
    }
    first = build_advanced(AdvancedInput(**options), [a, b])
    second = build_advanced(
        AdvancedInput(**(options | {"first": source(b), "second": source(a)})), [b, a],
    )
    assert first["chart"] == second["chart"]
    assert len(first["chart"]["cusps"]) == 12
    assert first["chart"]["planets"][0]["retrograde"] is None
    raw = {**first["members"][0]["chart"], "place_source": {"source": "manual"}}
    other = {**raw, "cusps": [(value + 180) % 360 for value in raw["cusps"]]}
    chart, evidence = composite(raw, other)
    assert "place_source" not in chart
    assert not chart["cusps"]
    assert not evidence["houses_defined"]
    assert len(evidence["tie_points"]) == 12
    assert all(body["house"] is None for body in chart["planets"])


def test_unpublished_spherical_midpoint_uses_utc_and_checks_antipodes():
    first = datetime.fromisoformat("2000-01-01T12:00:00+08:00")
    second = datetime.fromisoformat("2000-01-02T12:00:00-05:00")
    a = Location(latitude=0, longitude=179)
    b = Location(latitude=0, longitude=-179)
    clock, latitude, longitude = location_time_midpoint(first, second, a, b)
    assert clock == datetime(2000, 1, 1, 22, 30, tzinfo=UTC)
    assert latitude == 0 and abs(longitude) == 180
    assert location_time_midpoint(second, first, b, a) == (clock, latitude, longitude)
    with pytest.raises(ApiError, match="反足"):
        location_time_midpoint(first, second, a, Location(latitude=0, longitude=-1))
    with pytest.raises(ApiError, match="地极"):
        location_time_midpoint(
            first, second, Location(latitude=45, longitude=0), Location(latitude=45, longitude=180),
        )
    with pytest.raises(ValidationError):
        AdvancedInput(method="davison", first=source(person()))


def test_return_boundary_and_zero_wrap():
    start = datetime(2025, 1, 1, tzinfo=UTC)
    end = start + timedelta(days=2)

    def longitude(instant):
        return (359 + (instant - start).total_seconds() / 86400) % 360

    assert first_return(start, end, 359, longitude) == start
    result = first_return(start, end, 0, longitude)
    assert abs((result - (start + timedelta(days=1))).total_seconds()) < 0.1
    for target in (1, 180):
        with pytest.raises(ApiError, match="没有找到返回时刻"):
            first_return(start, end, target, longitude)


@pytest.mark.parametrize(("method", "goal", "reference"), [
    ("solar-return", "太阳", "2025-12-31T19:17:48.316863+00:00"),
    ("lunar-return", "月亮", "2025-01-22T19:17:38.983098+00:00"),
])
def test_real_returns_keep_instant_across_two_locations(method, goal, reference):
    native = person()
    london = {"latitude": 51.5074, "longitude": -0.1278, "timezone": "UTC"}
    seoul = {"latitude": 37.5665, "longitude": 126.978, "timezone": "UTC"}
    results = [
        build(method, native, target_date=date(2025, 1, 1), location=location)
        for location in (london, seoul)
    ]
    first, second = results
    assert first["details"]["body"] == goal
    assert abs(first["details"]["residual"]) < 0.000015
    assert first["chart"]["utc"] == second["chart"]["utc"]
    # Independent Swiss Ephemeris 2.10 Moshier crossings.
    difference = datetime.fromisoformat(first["chart"]["utc"]) - datetime.fromisoformat(reference)
    assert abs(difference.total_seconds()) < 2
    assert first["chart"]["ascendant"] != second["chart"]["ascendant"]
    assert first["chart"]["planets"][0]["longitude"] == second["chart"]["planets"][0]["longitude"]
    assert abs(signed_delta(first["details"]["return_degree"], first["details"]["birth_degree"])) < 0.000015


def test_progression_mappings_and_arc_use_the_documented_units():
    assert mapped_days("tertiary", 27) == 0
    assert mapped_days("tertiary", 28) == 1
    assert mapped_days("tertiary", 55) == 2
    assert mapped_days("secondary", 365) == pytest.approx(0.99933688)
    native = person(2000, 3, 20, "05:00")
    for method in ("secondary", "tertiary", "solar-arc"):
        zero = build(method, native, target_date=date(2000, 3, 20))
        assert zero["chart"]["planets"][0]["longitude"] == zero["members"][0]["chart"]["planets"][0]["longitude"]
    progress = build("secondary", native, target_date=date(2025, 3, 20))
    arc = build("solar-arc", native, target_date=date(2025, 3, 20))
    base = arc["members"][0]["chart"]
    assert base["cusps"] == progress["chart"]["cusps"]
    assert base["planets"][0]["longitude"] > 359
    assert 0 < arc["chart"]["planets"][0]["longitude"] < 30
    assert 20 < arc["details"]["solar_arc"] < 30
    assert arc["chart"]["planets"][0]["longitude"] == pytest.approx(progress["chart"]["planets"][0]["longitude"], abs=2e-6)
    for original, moved in zip(base["planets"], arc["chart"]["planets"], strict=True):
        assert original["house"] == moved["house"]
        assert moved["retrograde"] is None
        assert signed_delta(moved["longitude"], original["longitude"]) == pytest.approx(
            arc["details"]["solar_arc"], abs=2e-6,
        )


def test_classical_periods_birthdays_and_sect():
    birth = datetime(2000, 1, 1, 12, tzinfo=UTC)
    assert solar_altitude(julian_day(birth), 0, 0) > 60
    assert solar_altitude(julian_day(birth - timedelta(hours=12)), 0, 0) < -60
    day = firdaria(birth, birth + timedelta(days=365.2422 * 10), 0, "UTC")
    night = firdaria(birth, birth, -30, "Asia/Shanghai")
    assert day["sect"] == "昼盘"
    assert [p["ruler"] for p in day["periods"] if p["active"]] == ["金星"]
    assert day["periods"][0]["end"] == day["periods"][1]["start"]
    assert len(day["periods"][0]["subperiods"]) == 7
    assert [p["ruler"] for p in night["periods"]] == [
        "月亮", "土星", "木星", "火星", "太阳", "金星", "水星", "北交点", "南交点",
    ]
    assert sum(p["years"] for p in night["periods"]) == 75
    assert not night["periods"][-1]["subperiods"]
    assert night["periods"][0]["start"].endswith("+08:00")
    before = annual_profections(date(2000, 2, 29), date(2023, 2, 27), 359.9)
    after = annual_profections(date(2000, 2, 29), date(2023, 2, 28), 359.9)
    restart = annual_profections(date(2000, 2, 29), date(2024, 2, 29), 359.9)
    assert (before["age"], after["age"], restart["age"]) == (22, 23, 24)
    active = next(p for p in restart["periods"] if p["active"])
    assert (active["house"], active["sign"], active["ruler"]) == (1, "pisces", "木星")


def test_relocation_retains_birth_instant_and_requires_coordinates_and_time():
    native = person()
    location = {"latitude": 35.6762, "longitude": 139.6503, "timezone": "Asia/Tokyo", "place": "东京"}
    result = build("relocation", native, house_system="placidus", location=location)
    origin, relocated = result["members"][0]["chart"], result["chart"]
    assert relocated["utc"] == origin["utc"]
    assert relocated["local_time"].endswith("+09:00")
    assert relocated["cusps"] != origin["cusps"]
    assert relocated["ascendant"] == pytest.approx(155.2486317, abs=0.0001)
    assert relocated["midheaven"] == pytest.approx(62.1917173, abs=0.0001)
    assert [p["longitude"] for p in relocated["planets"]] == [p["longitude"] for p in origin["planets"]]
    with pytest.raises(ApiError, match="出生时刻"):
        build("relocation", person(clock=None), location=location)
    with pytest.raises(ApiError, match="高纬度"):
        build("relocation", native, house_system="placidus", location=location | {"latitude": 80})


def test_return_crosses_local_calendar_year_and_lunar_window_can_be_expanded():
    native = person()
    tokyo = {"latitude": 35.6762, "longitude": 139.6503, "timezone": "Asia/Tokyo"}
    solar = build("solar-return", native, target_date=date(2025, 1, 1), location=tokyo)
    assert solar["chart"]["utc"].startswith("2025-12-31T19:17:")
    assert solar["chart"]["local_time"].startswith("2026-01-01T04:17:")
    assert abs(solar["details"]["residual"]) < 0.000015
    options = {"target_date": date(2025, 1, 1), "location": tokyo}
    with pytest.raises(ApiError, match="没有找到返回时刻"):
        build("lunar-return", native, window_days=1, **options)
    assert build("lunar-return", native, window_days=30, **options)["details"]["window_days"] == 30


@pytest.mark.parametrize("method", ("tertiary", "secondary", "solar-arc"))
def test_progression_rejects_target_before_the_local_birthday(method):
    native = person()
    with pytest.raises(ApiError, match="出生日期当天或之后"):
        build(method, native, target_date=date(1999, 12, 31))


@pytest.mark.parametrize("method", [
    "composite", "solar-return", "lunar-return", "tertiary", "secondary", "solar-arc", "firdaria", "profection", "relocation",
])
def test_method_guide_resolves_saved_chart(method):
    from app.readings.interpretation import build_document, resolve

    first = person()
    members = [first]
    opts = {"method": method, "first": source(first), "house_system": "equal"}
    if method == "composite":
        second = person(2002)
        opts["second"] = source(second)
        members.append(second)
    if method not in ("composite", "relocation"):
        opts["target_date"] = date(2026, 12, 1)
    if method in ("solar-return", "lunar-return", "relocation"):
        opts["location"] = {"place": "伦敦", "latitude": 51.5, "longitude": -0.12, "timezone": "Europe/London"}
    r = build_advanced(AdvancedInput.model_validate(opts), members)
    doc = build_document("advanced-astro", r, {}, None, r["version"], reading_id="test")
    assert len(doc["sections"]) == 1 and doc["sections"][0]["id"] == method
    assert "仍可核对" not in doc["summary"]
    assert all(resolve(r, f["path"]) is not None for f in doc["facts"])
    assert "/convention" in [f["path"] for f in doc["facts"]]
