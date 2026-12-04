from datetime import date
from itertools import product

import pytest
from pydantic import ValidationError

from app.readings import rules
from app.readings.bazi import BirthInput, build_bazi, compare_pillars
from app.readings.rules import calendar_day, cast_liuyao, draw_tarot, hexagram, spreads
from app.readings.snapshots import make_snapshot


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


def test_every_moving_yao_flips_only_its_own_position():
    for still, moving, change in ((7, 9, 8), (8, 6, 7)):
        for index in range(6):
            entered = [still] * 6
            entered[index] = moving
            expected = [still] * 6
            expected[index] = change
            assert rules.changed_yao(entered) == expected
            cast = cast_liuyao(entered)
            assert cast["moving_lines"] == [index + 1]
            assert cast["changed_hexagram"] == hexagram(expected)


def test_star_dice_cover_all_twelve_versioned_faces(monkeypatch):
    outputs = []
    for index in range(12):
        monkeypatch.setattr(rules.secrets, "randbelow", lambda size, n=index: n)
        monkeypatch.setattr(rules.secrets, "choice", lambda values, n=index: values[n])
        item = rules.roll_dice()
        assert item["mapping_version"] == rules.DICE_VERSION
        assert item["house"] == index + 1
        assert [face["label"] for face in item["faces"]] == [item["planet"], item["sign_name"], f"第{index + 1}宫"]
        outputs.append(item["faces"])
    assert all(len({item[die]["id"] for item in outputs}) == 12 for die in range(3))


def test_book_excludes_previous_id_and_legacy_text(monkeypatch):
    monkeypatch.setattr(rules.secrets, "choice", lambda pages: pages[0])
    first = rules.open_book()
    assert first["entry_id"] and first["content_version"] == rules.BOOK_VERSION
    next_page = rules.open_book(previous_entry_id=first["entry_id"])
    assert next_page["entry_id"] != first["entry_id"]
    assert rules.open_book(previous_answer=first["answer"]) == next_page


def test_calendar_uses_same_phase_id_on_different_local_dates():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from app.readings.calendar import calendar_month

    china = calendar_month(2026, 2, ZoneInfo("Asia/Shanghai"))
    utc = calendar_month(2026, 2, ZoneInfo("UTC"))
    china_full = next(item for item in china["events"] if item["name"] == "望（满月）")
    utc_full = next(item for item in utc["events"] if item["name"] == "望（满月）")
    assert china_full["id"] == utc_full["id"]
    assert china_full["date"] == "2026-02-02"
    assert utc_full["date"] == "2026-02-01"
    # Hong Kong Observatory Almanac 2026, February: 2 February 06:09 HKT.
    assert abs((datetime.fromisoformat(china_full["local"]) - datetime.fromisoformat("2026-02-02T06:09:00+08:00")).total_seconds()) < 60


def test_calendar_keeps_lunar_leap_and_statutory_days_separate():
    from datetime import date
    from zoneinfo import ZoneInfo

    from app.readings.calendar import calendar_detail, calendar_terms

    china = ZoneInfo("Asia/Shanghai")
    tokyo = ZoneInfo("Asia/Tokyo")
    leap = calendar_detail(date(2020, 5, 23), china)
    assert leap["lunar"]["leap_month"] and leap["lunar"]["day"] == 1
    assert leap["holiday_source"] is None
    spring = calendar_detail(date(2026, 2, 17), china)
    assert (spring["lunar"]["month"], spring["lunar"]["day"]) == (1, 1)
    assert spring["holiday"] == {"kind": "holiday", "name": "春节"}
    assert spring["moon_phase"]["basis"] == "local_noon"
    assert any(event["name"] == "朔（新月）" and event["local"][11:16] != "12:00" for event in spring["events"])
    assert calendar_detail(date(2027, 1, 31), china)["holiday"] == {"kind": "work", "name": "春节"}
    rain_china = next(item for item in calendar_terms(2026, china)["events"] if item["name"] == "雨水")
    rain_tokyo = next(item for item in calendar_terms(2026, tokyo)["events"] if item["name"] == "雨水")
    assert rain_china["id"] == rain_tokyo["id"]
    assert rain_china["date"] == "2026-02-18" and rain_tokyo["date"] == "2026-02-19"
    assert len(calendar_terms(1901, china)["events"]) == len(calendar_terms(2099, china)["events"]) == 24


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
    birth = BirthInput(year=1990, month=8, day=8, birth_time="03:00", timezone="Asia/Shanghai")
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


@pytest.mark.parametrize(
    ("clock", "gender", "soul", "body", "element", "placements"),
    [
        ("00:30", "male", "寅", "寅", "火六局", "天梁子 廉贞丑 七杀丑 天同辰 武曲巳 破军巳 太阳午 天府未 天机申 太阴申 紫微酉 贪狼酉 巨门戌 天相亥"),
        ("01:30", "female", "丑", "卯", "水二局", "天机子 紫微丑 破军丑 天府卯 太阴辰 廉贞巳 贪狼巳 巨门午 天相未 天同申 天梁申 武曲酉 七杀酉 太阳戌"),
    ],
)
def test_ziwei_matches_traditional_examples_and_independent_star_placements(clock, gender, soul, body, element, placements):
    from app.readings.ziwei import build_ziwei

    # 《紫微斗数全书》卷二 “安身命例” plus ZHENYI-ORG/zhenyi-ziwei (30de6e9), fixed branch input.
    birth = BirthInput(year=1984, month=2, day=2, birth_time=clock)
    chart = build_ziwei(birth, gender, "midnight", "split_after_15", date(2026, 11, 30))
    assert [chart["palaces"][chart[key]]["branch"] for key in ("soul_palace", "body_palace")] == [soul, body]
    assert chart["element"] == element
    assert sorted(star["name"] + palace["branch"] for palace in chart["palaces"] for star in palace["major"]) == sorted(placements.split())
    assert {item["kind"]: item["star"] for item in chart["transformations"]} == {"禄": "廉贞", "权": "破军", "科": "武曲", "忌": "太阳"}
    assert chart["period"]["yearly"]["stem"] == "丙"


def test_ziwei_leap_month_late_rat_and_nominal_year_are_explicit():
    from app.core.errors import ApiError
    from app.readings.ziwei import build_ziwei

    target = date(2026, 2, 17)
    late = BirthInput(year=1984, month=2, day=2, birth_time="23:30")
    same = build_ziwei(late, "male", "midnight", "split_after_15", target)
    next_day = build_ziwei(late, "male", "late_zi", "split_after_15", target)
    assert same["input"]["hour_index"] == next_day["input"]["hour_index"] == 12
    assert same["input"]["effective_date"] == "1984-02-02"
    assert next_day["input"]["effective_date"] == "1984-02-03"
    assert same["lunar_parts"]["lunarDay"] == 1 and next_day["lunar_parts"]["lunarDay"] == 2
    assert same["palaces"] != next_day["palaces"]
    leap = BirthInput(year=2023, month=2, day=16, calendar="lunar", leap_month=True, birth_time="03:00")
    split = build_ziwei(leap, "female", "midnight", "split_after_15", target)
    unsplit = build_ziwei(leap, "female", "midnight", "same_month", target)
    assert split["input"]["date"] == unsplit["input"]["date"] == "2023-04-06"
    assert split["palace_month"] == 3 and unsplit["palace_month"] == 2
    assert split["soul_palace"] != unsplit["soul_palace"]
    assert split["period"]["year"] == 2026 and split["period"]["year_start"] == "2026-02-17"
    with pytest.raises(ApiError, match="补充出生时刻"):
        build_ziwei(leap.model_copy(update={"birth_time": None}), "female", "midnight", "same_month", target)


def test_natal_date_range_preserves_unknown_time_and_reference_frame():
    from app.readings.astro import AstroInput, aspect_between, build_astro

    assert aspect_between(359, 1) == (2, 0, "合相", 2)
    payload = AstroInput(birth=BirthInput(year=2000, month=1, day=1, timezone="Europe/London"), extras=True, node_type="mean")
    chart = build_astro(payload)
    assert chart["mode"] == "date" and chart["utc"] is None
    assert chart["utc_start"] == "2000-01-01T00:00:00+00:00" and chart["utc_end"] == "2000-01-01T23:59:59+00:00"
    assert chart["ascendant"] is chart["midheaven"] is None
    assert chart["cusps"] == chart["aspects"] == []
    assert all(body["house"] is None and body["longitude"] is None for body in chart["planets"])
    moon = next(body["range"] for body in chart["planets"] if body["id"] == "moon")
    # Horizons 301, apparent geocentric ecliptic longitude at 2000-01-01 12:00 UTC.
    assert moon["from"] < 223.323786 < moon["to"]
    assert chart["planets"][-1]["id"] == "mean_node" and chart["node_type"] == "mean"


def test_transit_search_detects_wrap_and_repeat_contacts_without_false_opposition():
    from app.readings.astro_transit import crossing_times

    assert list(crossing_times(lambda t: ((359 + 2*t) % 360, 2), 0, [0, 1])) == pytest.approx([.5])
    assert list(crossing_times(lambda t: (178 + 4*t, 4), 0, [0, 1])) == []

    def retrograde(t):
        return (359 + (t-1)*(t-2)*(t-3) + 1) % 360, 3*t*t - 12*t + 11

    brackets = [0, 2-(3**.5)/3, 2+(3**.5)/3, 4]
    assert list(crossing_times(retrograde, 0, brackets)) == pytest.approx([1, 2, 3])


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


@pytest.mark.parametrize(("method", "source"), [
    (None, "手动选牌"), ("manual", "手动选牌"), ("quick", "快速抽牌"), ("mixed", "手选后快速补齐"),
])
def test_tarot_snapshot_preserves_selection_method(method, source):
    request = {"spread_id": "timeline", "positions": [12, 21, 36]}
    if method is not None:
        request["selection_method"] = method
    result = draw_tarot("timeline", request["positions"], seed=b"b13-snapshot")
    snapshot = make_snapshot("tarot", request, result, "tarot-3")
    assert snapshot["input_source"] == source
    assert snapshot["configuration"]["positions"] == request["positions"]
