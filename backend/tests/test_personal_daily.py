from datetime import date, datetime, timedelta

import pytest

from app.core.errors import ApiError
from app.readings.astro import aspect_between, julian_day, planetary_position
from app.readings.personal_daily import (
    PersonalDayInput,
    active_windows,
    day_bounds,
    example_day,
    profile_day,
)


def sample(day, timezone):
    return example_day(PersonalDayInput(day=day, timezone=timezone))


def exact(result, first, second, angle):
    for event in result["facts"]["events"]:
        if (event["first"], event["second"], event["angle"]) == (first, second, angle):
            return next(mark for mark in event["marks"] if mark["kind"] == "exact")
    pytest.fail("Expected a verified aspect")


def test_daily_exact_replays_across_date_boundaries():
    shanghai = sample("2025-01-01", "Asia/Shanghai")
    new_york = sample("2024-12-31", "America/New_York")
    local_mark = exact(shanghai, "moon", "jupiter", 90)
    other_mark = exact(new_york, "moon", "jupiter", 90)
    assert local_mark == {
        "kind": "exact", "utc": "2025-01-01T02:23:22+00:00", "local": "2025-01-01T10:23:22+08:00",
    }
    assert other_mark == {**local_mark, "local": "2024-12-31T21:23:22-05:00"}
    moon, _ = planetary_position("MOON", julian_day(datetime.fromisoformat(local_mark["utc"])), 0, 0)
    jupiter = next(body for body in shanghai["facts"]["natal"]["planets"] if body["id"] == "jupiter")
    separation, angle, _, orb = aspect_between(moon, jupiter["longitude"])
    assert angle == 90 and separation == pytest.approx(90, abs=0.0001) and orb < 0.0001
    assert sample("2024-12-31", "Asia/Shanghai")["facts"]["events"][0]["second"] == "sun"
    assert sample("2025-01-02", "Asia/Shanghai")["facts"]["events"][0]["second"] == "neptune"


def test_local_day_window_accounts_for_clock_changes_and_skipped_date():
    spring = day_bounds(date(2025, 3, 9), "America/New_York")
    fall = day_bounds(date(2025, 11, 2), "America/New_York")
    assert spring[1] - spring[0] == timedelta(hours=23)
    assert fall[1] - fall[0] == timedelta(hours=25)
    assert day_bounds(date(1972, 1, 7), "Africa/Monrovia")[0].isoformat() == "1972-01-07T00:44:30+00:00"
    with pytest.raises(ApiError, match="跳过了这一天"):
        day_bounds(date(2011, 12, 30), "Pacific/Apia")
    no_contact = active_windows(lambda moment: (40 + moment, 1), 0, [0, 1])
    assert no_contact == []


def test_profiles_hide_positions_that_require_missing_data():
    payload = PersonalDayInput(day="2025-01-01")
    birth = {"year": 2000, "month": 1, "day": 1, "timezone": "Europe/London"}
    date_only = profile_day(payload, birth, {})
    facts = date_only["facts"]
    assert facts["missing"] == ["time", "location"] and facts["events"] == []
    assert facts["natal"]["ascendant"] is None and facts["natal"]["cusps"] == []
    assert all(body["longitude"] is None and body["range"] for body in facts["natal"]["planets"])

    from app.readings.astro_period import PeriodInput, build_period

    long_period = build_period(PeriodInput(date=payload.day, period="month"), facts["natal"], {})
    assert long_period["count"] == 0 and "摩羯座" in long_period["summary"]
    assert long_period["action"] and long_period["index"]["coverage"] == 0

    timed = profile_day(payload, {**birth, "birth_time": "12:00"}, {})
    facts = timed["facts"]
    assert facts["missing"] == ["location"] and facts["events"]
    assert facts["natal"]["utc"] == "2000-01-01T12:00:00+00:00"
    assert facts["natal"]["ascendant"] is None and facts["natal"]["cusps"] == []


def test_reference_index_uses_full_deduplicated_evidence_and_neutral_baseline():
    from app.readings.fortune_index import DIMENSIONS, reference_index

    planets = {body for _, bodies, _ in DIMENSIONS.values() for body in bodies}
    natal = {"mode": "timed", "planets": [{"id": body} for body in planets]}

    def event(key, body, angle, orb):
        return {"id": key, "second": body, "angle": angle, "orb": orb, "transit_name": "木星",
                "natal_name": body, "name": str(angle)}

    def score(events, chart=natal, **kwargs):
        return reference_index(events, chart, start="2026-12-01T16:00:00+00:00",
                               end="2026-12-02T16:00:00+00:00", source="test", orb_limit=3, **kwargs)

    love_one = event("a", "moon", 120, 0)
    love_two = event("b", "moon", 90, 0)
    career = event("c", "mars", 60, 0)
    result = score([love_one, love_two, love_one, career])
    assert [d["value"] for d in result["dimensions"]] == [54, 50, 62, 50]
    assert result["overall"] == 54 and result["coverage"] == 4
    assert [e["id"] for e in result["dimensions"][0]["events"]] == ["a", "b"]
    assert score([event("boundary", "moon", 120, 2.99)])["dimensions"][0]["value"] == 50
    assert score([event("exact", "moon", 0, 0)], exact=True)["dimensions"][0]["value"] == 50
    assert score([])["overall"] == 50
    assert score([], {**natal, "mode": "date"})["coverage"] == 0
    incomplete = score([event("gap", "moon", 120, None)])
    assert incomplete["overall"] is None and incomplete["coverage"] == 3


def test_beijing_calendar_day_and_historical_clock_contract():
    from datetime import date, datetime

    from app.core.beijing_time import BEIJING_TIME_ZONE, beijing_day
    from app.readings.bazi import BirthInput, build_bazi

    assert beijing_day(datetime.fromisoformat("2026-12-01T15:59:59Z")) == date(2026, 12, 1)
    assert beijing_day(datetime.fromisoformat("2026-12-01T16:00:00Z")) == date(2026, 12, 2)
    assert beijing_day(datetime.fromisoformat("2026-12-31T11:00:00-05:00")) == date(2027, 1, 1)
    assert beijing_day(datetime.fromisoformat("2024-02-28T16:00:00Z")) == date(2024, 2, 29)
    birth = BirthInput(year=1990, month=8, day=8, birth_time="03:00")
    assert birth.timezone == BEIJING_TIME_ZONE
    assert build_bazi(birth)["birth_utc"] == "1990-08-07T19:00:00+00:00"
    assert build_bazi(birth.model_copy(update={"timezone": "Asia/Shanghai"}))["birth_utc"] == "1990-08-07T18:00:00+00:00"
