from datetime import date
from itertools import product

import pytest
from pydantic import ValidationError

from app.readings import rules
from app.readings.bazi import BirthInput, build_bazi, compare_pillars
from app.readings.rules import calendar_day, cast_liuyao, draw_tarot, hexagram, spreads


@pytest.mark.parametrize("spread_id", list(spreads))
def test_tarot_spread_has_ordered_unique_cards(spread_id):
    expected = spreads[spread_id]["positions"]
    cards = draw_tarot(spread_id, list(range(len(expected))))["cards"]
    assert [card["position"] for card in cards] == expected
    assert len({card["index"] for card in cards}) == len(expected)
    assert all(0 <= card["index"] < 78 and card["meaning"] for card in cards)


def test_every_tarot_slot_has_a_stable_face_orientation_and_evidence():
    deck = [draw_tarot("single", [i], seed=b"test-deck")["cards"][0] for i in range(78)]
    assert len({c["name"] for c in deck}) == 78
    assert {c["reversed"] for c in deck} == {True, False}
    for card in deck:
        entry = rules.cards[card["index"]]
        assert card["meaning"] == entry[2 if card["reversed"] else 1]
        assert card["position_note"] == rules.tarot_catalog["position_notes"]["此刻"]
    daily = draw_tarot("single", [0], seed=b"test-deck", daily=True)["cards"][0]
    assert daily["position"] == "今日"
    assert daily["position_note"] == rules.tarot_catalog["position_notes"]["今日"]


def test_liuyao_preserves_bottom_first_order_and_static_hexagram():
    static = cast_liuyao([7, 7, 7, 7, 7, 7])
    assert static["hexagram"] == "乾"
    assert static["changed_hexagram"] is None
    moving = cast_liuyao([9, 7, 7, 7, 7, 7])
    assert moving["changed_hexagram"] == "姤"
    assert moving["moving_lines"] == [1]
    assert len({hexagram(list(lines)) for lines in product((7, 8), repeat=6)}) == 64
    tossed = cast_liuyao(None)
    assert [sum(group) for group in tossed["coins"]] == [line["value"] for line in tossed["lines"]]


def test_bazi_reference_and_unknown_time():
    birth = BirthInput(year=2022, month=8, day=28, birth_time="01:50")
    chart = build_bazi(birth)
    assert [pillar["ganzhi"] for pillar in chart["pillars"].values()] == [
        "壬寅",
        "戊申",
        "癸丑",
        "癸丑",
    ]
    unknown = build_bazi(BirthInput(year=2022, month=8, day=28))
    assert unknown["pillars"]["hour"] is None
    assert sum(unknown["elements"].values()) == 6


def test_bazi_major_cycles_follow_the_month_pillar_in_both_directions():
    birth = BirthInput(year=2022, month=8, day=28, birth_time="01:50")
    male = build_bazi(birth, gender="male")
    female = build_bazi(birth, gender="female")
    assert male["major_cycles"]["direction"] == "forward"
    assert female["major_cycles"]["direction"] == "backward"
    assert [item["ganzhi"] for item in male["major_cycles"]["periods"][:2]] == ["己酉", "庚戌"]
    assert [item["ganzhi"] for item in female["major_cycles"]["periods"][:2]] == ["丁未", "丙午"]
    assert male["major_cycles"]["periods"][0]["start"] == "2026-04-15 13:50:00"
    assert male["major_cycles"]["periods"][0]["end"] == male["major_cycles"]["periods"][1]["start"]
    assert male["pillars"]["month"]["self_stage"] == "病"
    assert build_bazi(birth)["major_cycles"] == {"status": "need_gender"}
    cusp = BirthInput(year=2024, month=2, day=4, birth_time="16:27")
    assert build_bazi(cusp, gender="male", minute_precision=True)["major_cycles"] == {
        "status": "need_birth_time"
    }


def test_bazi_pair_only_compares_known_cross_chart_pillars():
    first = {"pillars": {"day": {"ganzhi": "甲子"}, "hour": None}}
    second = {"pillars": {"day": {"ganzhi": "己丑"}, "hour": {"ganzhi": "庚午"}}}
    assert compare_pillars(first, second) == [
        {"type": "天干五合", "left": "日柱", "right": "日柱", "pair": "甲己"},
        {"type": "地支六合", "left": "日柱", "right": "日柱", "pair": "子丑"},
        {"type": "地支六冲", "left": "日柱", "right": "时柱", "pair": "子午"},
    ]


def test_bazi_solar_term_crossover_does_not_assume_noon():
    early = build_bazi(BirthInput(year=2024, month=2, day=4, birth_time="08:00"))
    late = build_bazi(BirthInput(year=2024, month=2, day=4, birth_time="22:00"))
    unknown = build_bazi(BirthInput(year=2024, month=2, day=4))
    assert early["pillars"]["year"]["ganzhi"] != late["pillars"]["year"]["ganzhi"]
    assert unknown["pillars"]["year"] is None
    assert unknown["pillars"]["month"] is None
    assert unknown["candidates"] == {"year": ["癸卯", "甲辰"], "month": ["乙丑", "丙寅"]}


def test_bazi_lichun_minute_preserves_uncertainty_until_seconds_supplied():
    parts = {"year": 2024, "month": 2, "day": 4}
    minute = build_bazi(BirthInput(**parts, birth_time="16:27"), minute_precision=True)
    assert minute["time_precision"] == "minute"
    assert minute["month_terms"] is None
    assert minute["candidates"] == {"year": ["癸卯", "甲辰"], "month": ["乙丑", "丙寅"]}
    assert minute["pillars"]["day"]["ganzhi"] == "戊戌"
    assert minute["pillars"]["hour"]["ganzhi"] == "庚申"
    assert sum(minute["elements"].values()) == 4
    for clock, expected in (("16:27:06", "乙丑"), ("16:27:07", "丙寅")):
        exact = build_bazi(BirthInput(**parts, birth_time=clock))
        assert exact["time_precision"] == "second"
        assert exact["pillars"]["month"]["ganzhi"] == expected


def test_bazi_lichun_is_simultaneous_across_birth_places():
    for zone, before, after in (
        ("Asia/Shanghai", "16:25", "16:29"),
        ("Etc/UTC", "08:25", "08:29"),
        ("America/New_York", "03:25", "03:29"),
    ):
        for clock, expected in ((before, ["癸卯", "乙丑"]), (after, ["甲辰", "丙寅"])):
            birth = BirthInput(year=2024, month=2, day=4, birth_time=clock, timezone=zone)
            chart = build_bazi(birth, longitude=104.0665)
            assert [chart["pillars"][key]["ganzhi"] for key in ("year", "month")] == expected
            assert chart["month_terms"][1 if clock == before else 0]["name"] == "立春"


def test_bazi_apparent_time_keeps_term_pillars_and_can_cross_midnight():
    birth = BirthInput(year=2022, month=8, day=28, birth_time="00:20")
    civil = build_bazi(birth)
    solar = build_bazi(birth, longitude=104.0665)
    assert solar["effective_time"].startswith("2022-08-27T23:")
    assert -70 * 60 < solar["clock_shift_seconds"] < -60 * 60
    for key in ("year", "month"):
        assert solar["pillars"][key]["ganzhi"] == civil["pillars"][key]["ganzhi"]
    assert solar["pillars"]["day"]["ganzhi"] == "壬子"
    assert solar["pillars"]["hour"]["ganzhi"] == "庚子"
    unknown = build_bazi(BirthInput(year=2022, month=8, day=28), longitude=104.0665)
    assert unknown["candidates"]["day"] == ["壬子", "癸丑"]
    assert unknown["day_master"] is None


def test_bazi_apparent_time_preserves_the_local_date_line_convention():
    birth = BirthInput(year=2024, month=2, day=4, birth_time="12:00", timezone="Pacific/Kiritimati")
    solar = build_bazi(birth, longitude=-157.4)
    assert solar["effective_time"].startswith("2024-02-04T11:")
    assert -60 * 60 < solar["clock_shift_seconds"] < 0
    assert solar["pillars"]["day"] == build_bazi(birth)["pillars"]["day"]


def test_bazi_historical_dst_keeps_fixed_solar_term_time_reference():
    birth = BirthInput(year=1990, month=8, day=8, birth_time="03:00")
    summer = build_bazi(birth)
    equivalent = build_bazi(
        BirthInput(year=1990, month=8, day=7, birth_time="18:00", timezone="Etc/UTC")
    )
    assert summer["birth_utc"] == "1990-08-07T18:00:00+00:00"
    assert summer["month_terms"] == equivalent["month_terms"]
    assert [summer["pillars"][key]["ganzhi"] for key in ("year", "month")] == [
        equivalent["pillars"][key]["ganzhi"] for key in ("year", "month")
    ]
    with pytest.raises(ValidationError, match="跳过了这个日期"):
        BirthInput(year=2011, month=12, day=30, timezone="Pacific/Apia")


def test_bazi_day_and_hour_share_the_selected_zi_boundary():
    birth = BirthInput(year=2022, month=8, day=28, birth_time="23:30")
    civil = build_bazi(birth)["pillars"]
    late_zi = build_bazi(birth, late_zi=True)["pillars"]
    next_day = build_bazi(BirthInput(year=2022, month=8, day=29, birth_time="00:00"))["pillars"]
    assert [civil[part]["ganzhi"] for part in ("day", "hour")] == ["癸丑", "壬子"]
    assert late_zi["day"] == next_day["day"]
    assert late_zi["hour"] == next_day["hour"]
    assert late_zi["hour"]["growth_stage"] == "沐浴"
    unknown = build_bazi(BirthInput(year=2022, month=8, day=28), late_zi=True)
    assert unknown["day_master"] is None
    assert unknown["pillars"]["year"]["stem_ten_god"] is None
    assert unknown["pillars"]["month"]["growth_stage"] is None


def test_bazi_split_zi_keeps_the_day_pillar_and_continues_the_zi_double_hour():
    birth = BirthInput(year=2022, month=8, day=28, birth_time="23:30")
    chart = build_bazi(birth, split_zi=True)
    after_midnight = build_bazi(BirthInput(year=2022, month=8, day=29, birth_time="00:15"))
    assert chart["day_boundary"] == "local_midnight"
    assert chart["hour_stem_basis"] == "split_zi"
    assert chart["pillars"]["day"]["ganzhi"] == "癸丑"
    assert chart["pillars"]["hour"]["ganzhi"] == after_midnight["pillars"]["hour"]["ganzhi"]
    assert chart["pillars"]["hour"]["stem_ten_god"] == "伤官"


def test_lunar_leap_month_and_clock_fold():
    from app.readings.astro import AstroInput, build_astro

    leap = BirthInput(year=2020, month=4, day=1, calendar="lunar", leap_month=True)
    assert build_bazi(leap)["solar_date"] == "2020-05-23"
    fields = dict(year=2024, month=11, day=3, birth_time="01:30", timezone="America/New_York")
    with pytest.raises(ValidationError, match="出现两次"):
        BirthInput(**fields)
    for fold, expected in ((0, "2024-11-03T05:30:00+00:00"), (1, "2024-11-03T06:30:00+00:00")):
        birth = BirthInput(**fields, fold=fold)
        chart = build_astro(AstroInput(birth=birth, latitude=40.7, longitude=-74.0))
        assert chart["utc"] == expected


@pytest.mark.parametrize(
    ("day", "expected", "angle"),
    [
        (date(2024, 4, 8), "新月", 0),
        (date(2024, 4, 15), "上弦月", 90),
        (date(2024, 4, 23), "满月", 180),
        (date(2024, 5, 1), "下弦月", 270),
    ],
)
def test_moon_phase_against_2024_principal_phase_dates(day, expected, angle):
    from app.readings.astro import moon_phase

    phase = moon_phase(day, "America/New_York")
    assert phase["name"] == expected
    assert 0 <= phase["elongation"] < 360
    assert abs((phase["elongation"] - angle + 180) % 360 - 180) < 6


@pytest.mark.parametrize(
    "fields",
    [
        {"calendar": "lunar", "year": 2025, "month": 3, "day": 1, "leap_month": True},
        {"year": 2024, "month": 2, "day": 30},
        {
            "year": 2024,
            "month": 3,
            "day": 10,
            "birth_time": "02:30",
            "timezone": "America/New_York",
        },
    ],
)
def test_invalid_birth_input(fields):
    with pytest.raises(ValidationError):
        BirthInput(**fields)


def test_calendar_lunar_new_year():
    result = calendar_day(date(2024, 2, 10))
    assert (result["lunar"]["month"], result["lunar"]["day"]) == (1, 1)
    assert "春节" in result["festivals"]


def test_natal_calculation_uses_real_positions_cusps_and_timezone():
    from app.readings.astro import AstroInput, build_astro

    birth = BirthInput(year=2000, month=1, day=1, birth_time="12:00", timezone="Europe/London")
    query = AstroInput(birth=birth, latitude=51.5074, longitude=-0.1278)
    chart = build_astro(query)
    moon = next(body for body in chart["planets"] if body["id"] == "moon")
    assert moon["longitude"] == pytest.approx(223.323735, abs=0.001)
    assert chart["ascendant"] == pytest.approx(24.014589, abs=0.001)
    assert len(chart["cusps"]) == 12
    assert all(1 <= body["house"] <= 12 for body in chart["planets"])
    assert all(item["orb"] <= query.orb for item in chart["aspects"])

    sidereal = build_astro(
        query.model_copy(update={"zodiac": "sidereal", "house_system": "whole_sign"})
    )
    assert sidereal["ayanamsa"] == "lahiri"
    assert all(cusp % 30 == 0 for cusp in sidereal["cusps"])
    assert sidereal["planets"][1]["longitude"] != moon["longitude"]


def test_placidus_high_latitude_requires_explicit_house_change():
    from app.core.errors import ApiError
    from app.readings.astro import AstroInput, build_astro

    birth = BirthInput(year=2000, month=1, day=1, birth_time="12:00")
    with pytest.raises(ApiError, match="请选择等宫制或整宫制"):
        build_astro(AstroInput(birth=birth, latitude=69.6, longitude=18.9))


def test_study_changes_year_at_the_exact_term_and_counts_four_distinct_members():
    from datetime import timedelta

    from app.readings.bazi_study import build_study, spring, term_year

    boundary = spring(2027)
    assert term_year(boundary - timedelta(seconds=1)) == 2026
    assert term_year(boundary) == 2027
    before = build_bazi(BirthInput(year=2024, month=2, day=4, birth_time="16:26:30"))
    partial = build_bazi(BirthInput(year=2024, month=2, day=4))
    members = [
        {"id": str(i), "name": f"成员{i}", "chart": partial if i == 3 else before}
        for i in range(4)
    ]
    data = build_study(members, "relations", None, None, "合作", boundary)
    pairs = data["pairs"]
    assert len({tuple(p["ids"]) for p in pairs}) == 6
    assert sum(p["partial"] for p in pairs) == 3
    assert all(p["partial"] == ("3" in p["ids"]) for p in pairs)
