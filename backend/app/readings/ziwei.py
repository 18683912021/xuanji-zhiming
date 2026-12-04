from datetime import UTC, date, timedelta
from json import loads
from typing import Literal
from uuid import UUID

from lunar_python import Lunar, Solar
from pydantic import BaseModel
from x_iztro import Astro
from x_iztro.models import ChartConfig

from app.core.errors import ApiError
from app.readings.bazi import BirthInput, local_birth, solar_date, validate_zone

VERSION = "x-iztro-0.6.1-rules-v1"
type Gender = Literal["male", "female"]
type DayBoundary = Literal["midnight", "late_zi"]
type LeapPolicy = Literal["split_after_15", "same_month"]
CONFIG = ChartConfig(year_divide="normal", horoscope_divide="normal", age_divide="normal",
                     day_divide="current", algorithm="default", astro_type="heaven")
HOUR_BRANCHES = "子丑寅卯辰巳午未申酉戌亥子"
MUTAGENS = ("禄", "权", "科", "忌")


class ZiweiInput(BaseModel):
    profile_id: UUID
    gender: Gender | None = None
    day_boundary: DayBoundary = "midnight"
    leap_policy: LeapPolicy = "split_after_15"


def nominal_year(day: date) -> int:
    return Solar.fromYmd(day.year, day.month, day.day).getLunar().getYear()


def first_day(year: int) -> date:
    return date.fromisoformat(Lunar.fromYmd(year, 1, 1).getSolar().toYmd())


def initial_chart(birth: BirthInput, gender: Gender, boundary: DayBoundary, leap_policy: LeapPolicy):
    if birth.birth_time is None:
        raise ApiError(422, "ziwei_birth_hour_required", "补充出生时刻后才能确定命宫、身宫与星曜。")
    recorded = solar_date(birth)
    clock = local_birth(birth, recorded, birth.birth_time, validate_zone(birth.timezone))
    hour_index = (clock.hour + 1) // 2
    next_day = boundary == "late_zi" and hour_index == 12
    effective = recorded + timedelta(days=int(next_day))
    if effective.year > 2099:
        raise ApiError(422, "ziwei_outside_range", "采用晚子时换日后的日期已超出当前支持范围。")
    chart_index = 0 if next_day else hour_index
    chart = Astro().by_solar(effective.isoformat(), chart_index, gender,
                             fix_leap=leap_policy == "split_after_15", language="zh-CN", config=CONFIG)
    return chart, {
        "date": recorded.isoformat(), "effective_date": effective.isoformat(),
        "local_clock": clock.isoformat(), "utc": clock.astimezone(UTC).isoformat(),
        "timezone": birth.timezone, "calendar": birth.calendar,
        "input_date": f"{birth.year:04d}-{birth.month:02d}-{birth.day:02d}",
        "input_leap": birth.leap_month, "fold": birth.fold,
        "hour_index": hour_index, "chart_hour_index": chart_index, "hour_branch": HOUR_BRANCHES[hour_index],
        "gender": gender,
    }


def star_row(star: dict) -> dict:
    return {"key": star["key"], "name": star["name"], "brightness": star.get("brightness") or "",
            "transformation": star.get("mutagen") or ""}


def normalize_palaces(raw: dict) -> list[dict]:
    palaces = []
    for palace in raw["palaces"]:
        index = palace["index"]
        palaces.append({
            "index": index, "name": palace["name"], "branch": palace["earthlyBranch"], "stem": palace["heavenlyStem"],
            "body": palace["isBodyPalace"], "soul": palace["nameKey"] == "soulPalace",
            "major": [star_row(star) for star in palace["majorStars"]],
            "minor": [star_row(star) for star in palace["minorStars"]],
            "other": [star_row(star) for star in palace["adjectiveStars"]],
            "decade": palace["decadal"]["range"], "opposite": (index + 6) % 12,
            "trines": [(index + 4) % 12, (index + 8) % 12],
        })
    return palaces


def transform_stars(stem_layer: dict, palaces: list[dict]) -> list[dict]:
    placements = {
        star["key"]: palace["index"] for palace in palaces
        for star in [*palace["major"], *palace["minor"], *palace["other"]]
    }
    return [{"kind": kind, "star": name, "key": key, "palace": placements.get(key)}
            for kind, name, key in zip(MUTAGENS, stem_layer["mutagen"], stem_layer["mutagenStarKeys"], strict=True)]


def annual_state(chart, palaces: list[dict], target: date, earliest: date) -> dict:
    if target < earliest:
        raise ApiError(422, "ziwei_before_birth", "流年请选择出生之后的日期。")
    if not 1901 <= target.year <= 2099:
        raise ApiError(422, "ziwei_outside_range", "流年查询范围为 1901 至 2099 年。")
    details = loads(chart.horoscope(target.isoformat(), 0).to_json())
    age = details["age"]["nominalAge"]

    def layer(key: str) -> dict:
        item = details[key]
        return {
            "stem": item["heavenlyStem"], "branch": item["earthlyBranch"], "index": item["index"],
            "palace_names": item["palaceNames"], "transformations": transform_stars(item, palaces),
            "stars": [[star["name"] for star in lane] for lane in (item.get("stars") or [[] for _ in range(12)])],
        }

    decade = next((palace["decade"] for palace in palaces if palace["decade"][0] <= age <= palace["decade"][1]), None)
    year = nominal_year(target)
    return {
        "date": target.isoformat(), "year": year, "nominal_age": age, "year_start": first_day(year).isoformat(),
        "year_end": (first_day(year + 1) - timedelta(days=1)).isoformat(),
        "decadal": {**layer("decadal"), "age_range": decade} if decade else None,
        "yearly": layer("yearly"),
    }


def build_ziwei(
    birth: BirthInput, gender: Gender, boundary: DayBoundary, leap_policy: LeapPolicy, target: date,
    *, time_precision: Literal["minute", "second"] | None = None,
) -> dict:
    chart, inputs = initial_chart(birth, gender, boundary, leap_policy)
    raw = loads(chart.to_json())
    palaces = normalize_palaces(raw)
    lunar = raw["rawDates"]["lunarDate"]
    effective_month = (lunar["lunarMonth"] % 12) + 1 if (
        lunar["isLeap"] and lunar["lunarDay"] > 15 and leap_policy == "split_after_15"
    ) else lunar["lunarMonth"]
    stem, branch = raw["rawDates"]["chineseDate"]["yearly"]
    soul = next(palace for palace in palaces if palace["soul"])
    body = next(palace for palace in palaces if palace["body"])
    decades = sorted(palaces, key=lambda palace: palace["decade"][0])
    if time_precision is None:
        time_precision = "second" if birth.birth_time and birth.birth_time.second else "minute"
    earliest = date.fromisoformat(inputs["effective_date"])
    if target.isoformat() == inputs["date"] and target < earliest:
        target = earliest
    return {
        "version": VERSION, "input": {**inputs, "time_precision": time_precision},
        "lunar": raw["lunarDate"], "lunar_parts": lunar,
        "palace_month": effective_month, "year_stem": stem, "year_branch": branch,
        "soul_palace": soul["index"], "body_palace": body["index"], "soul_star": raw["soul"], "body_star": raw["body"],
        "element": raw["fiveElementsClass"], "palaces": palaces, "decade_start_age": decades[0]["decade"][0],
        "direction": "顺行" if (decades[1]["index"] - decades[0]["index"]) % 12 == 1 else "逆行",
        "transformations": [
            {"kind": star["transformation"], "star": star["name"], "key": star["key"], "palace": palace["index"]}
            for palace in palaces for star in [*palace["major"], *palace["minor"], *palace["other"]]
            if star["transformation"]
        ],
        "rules": {"day_boundary": boundary, "leap_policy": leap_policy, "year_start": "农历正月初一",
                  "age": "虚岁", "school": "iztro 默认天盘", "clock": "出生地当地钟表时间"},
        "period": annual_state(chart, palaces, target, earliest),
    }
