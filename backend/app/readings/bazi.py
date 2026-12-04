from collections import Counter
from datetime import UTC, date, datetime, time, timedelta, timezone
from math import atan2, cos, degrees, radians, sin
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from lunar_python import EightChar, Lunar, LunarYear, Solar
from lunar_python.util import LunarUtil
from pydantic import BaseModel, Field, model_validator
from pydantic_core import PydanticCustomError

from app.core.beijing_time import BEIJING_TIME_ZONE

BAZI_VERSION = "bazi-pillars-5"
TERM_ZONE = timezone(timedelta(hours=8))
J2000 = datetime(2000, 1, 1, 12, tzinfo=UTC)
GROWTH_START = dict(zip(LunarUtil.GAN[1:], "亥午寅酉寅酉巳子申卯", strict=True))
ELEMENTS = ("木", "火", "土", "金", "水")
PILLAR_LABELS = {"year": "年柱", "month": "月柱", "day": "日柱", "hour": "时柱"}
PAIR_RULES = (
    ("天干五合", 0, ("甲己", "乙庚", "丙辛", "丁壬", "戊癸")),
    ("地支六合", 1, ("子丑", "寅亥", "卯戌", "辰酉", "巳申", "午未")),
    ("地支六冲", 1, ("子午", "丑未", "寅申", "卯酉", "辰戌", "巳亥")),
    ("地支六害", 1, ("子未", "丑午", "寅巳", "卯辰", "申亥", "酉戌")),
)


def compare_pillars(first: dict, second: dict) -> list[dict]:
    relations = []
    for left_key, left in first["pillars"].items():
        for right_key, right in second["pillars"].items():
            if not left or not right:
                continue
            for name, index, pairs in PAIR_RULES:
                pair = left["ganzhi"][index] + right["ganzhi"][index]
                if pair in pairs or pair[::-1] in pairs:
                    relations.append(
                        {
                            "type": name,
                            "left": PILLAR_LABELS[left_key],
                            "right": PILLAR_LABELS[right_key],
                            "pair": pair,
                        }
                    )
    return relations


def validate_zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise PydanticCustomError("invalid_birth_timezone", "请输入有效的 IANA 时区。") from error


class BirthInput(BaseModel):
    calendar: Literal["solar", "lunar"] = "solar"
    year: Annotated[int, Field(ge=1901, le=2099)]
    month: Annotated[int, Field(ge=1, le=12)]
    day: Annotated[int, Field(ge=1, le=31)]
    birth_time: time | None = None
    timezone: Annotated[str, Field(max_length=64)] = BEIJING_TIME_ZONE
    leap_month: bool = False
    fold: Literal[0, 1] | None = None

    @classmethod
    def from_saved(cls, saved: dict) -> "BirthInput":
        # Older stored inputs without a zone used the historical Shanghai clock.
        return cls.model_validate({"timezone": "Asia/Shanghai", **saved})

    @model_validator(mode="after")
    def validate_birth(self) -> "BirthInput":
        if self.leap_month and self.calendar != "lunar":
            raise ValueError("闰月仅适用于农历。")
        day = solar_date(self)
        zone = validate_zone(self.timezone)
        if self.birth_time is not None:
            if self.birth_time.tzinfo is not None:
                raise ValueError("出生时间使用当地钟表时间，时区请单独提供。")
            local_birth(self, day, self.birth_time, zone)
        else:
            birth_day_bounds(day, zone)
        return self


def solar_date(birth: BirthInput) -> date:
    if birth.calendar == "solar":
        try:
            return date(birth.year, birth.month, birth.day)
        except ValueError as error:
            raise PydanticCustomError("invalid_solar_birth", "所选公历日期无效。") from error
    month = -birth.month if birth.leap_month else birth.month
    lunar_month = LunarYear.fromYear(birth.year).getMonth(month)
    if lunar_month is None or birth.day > lunar_month.getDayCount():
        raise PydanticCustomError("invalid_lunar_birth", "所选农历日期或闰月无效。")
    solar = Lunar.fromYmd(birth.year, month, birth.day).getSolar()
    return date(solar.getYear(), solar.getMonth(), solar.getDay())


def local_candidates(naive: datetime, zone: ZoneInfo) -> list[datetime]:
    valid = {}
    for fold in (0, 1):
        local = naive.replace(tzinfo=zone, fold=fold)
        instant = local.astimezone(UTC)
        if instant.astimezone(zone).replace(tzinfo=None) == naive:
            valid.setdefault(instant, local)
    return [valid[instant] for instant in sorted(valid)]


def local_birth(birth: BirthInput, day: date, clock: time, zone: ZoneInfo) -> datetime:
    valid = local_candidates(datetime.combine(day, clock), zone)
    if not valid:
        raise PydanticCustomError("skipped_birth_time", "所选出生时间落在夏令时跳过的区间。")
    if len(valid) == 2 and birth.fold is None:
        raise PydanticCustomError(
            "repeated_birth_time", "所选出生时间出现两次，请选择第一次或第二次。"
        )
    return next((item for item in valid if item.fold == birth.fold), valid[0])


def birth_day_bounds(day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min)
    end = datetime.combine(day, time(23, 59, 59))
    starts, ends = local_candidates(start, zone), local_candidates(end, zone)
    while not starts and start < end:
        start += timedelta(minutes=1)
        starts = local_candidates(start, zone)
    while not ends and end > start:
        end -= timedelta(minutes=1)
        ends = local_candidates(end, zone)
    if not starts or not ends:
        raise PydanticCustomError("skipped_birth_date", "出生地时区跳过了这个日期。")
    return starts[0], ends[-1]


def eight_char(clock: datetime, *, late_zi: bool = False) -> EightChar:
    chart = (
        Solar.fromYmdHms(clock.year, clock.month, clock.day, clock.hour, clock.minute, clock.second)
        .getLunar()
        .getEightChar()
    )
    chart.setSect(1 if late_zi else 2)
    return chart


def apparent_clock(local: datetime, longitude: float | None) -> datetime:
    if longitude is None:
        return local.replace(tzinfo=None)
    utc = local.astimezone(UTC)
    days = (utc - J2000).total_seconds() / 86400
    anomaly = radians((357.529 + 0.98560028 * days) % 360)
    mean_longitude = (280.459 + 0.98564736 * days) % 360
    sun_longitude = radians(mean_longitude + 1.915 * sin(anomaly) + 0.020 * sin(2 * anomaly))
    tilt = radians(23.439 - 0.00000036 * days)
    right_ascension = degrees(atan2(cos(tilt) * sin(sun_longitude), cos(sun_longitude)))
    equation_degrees = (mean_longitude - right_ascension + 180) % 360 - 180
    correction = round((longitude + equation_degrees) * 240)
    civil_offset = (local.replace(tzinfo=None) - utc.replace(tzinfo=None)).total_seconds()
    # Use the solar date nearest the local civil time across the Date Line.
    shift = (correction - civil_offset + 43200) % 86400 - 43200
    return local.replace(tzinfo=None) + timedelta(seconds=shift)


def growth_stage(stem: str, branch: str) -> str:
    forward = (LunarUtil.GAN.index(stem) - 1) % 2 == 0
    distance = LunarUtil.ZHI.index(branch) - LunarUtil.ZHI.index(GROWTH_START[stem])
    return EightChar.CHANG_SHENG[(distance if forward else -distance) % 12]


def pillar(ganzhi: str, day_stem: str | None, *, day: bool = False) -> dict:
    stem, branch = ganzhi
    hidden_stems = LunarUtil.ZHI_HIDE_GAN[branch]
    return {
        "ganzhi": ganzhi,
        "elements": LunarUtil.WU_XING_GAN[stem] + LunarUtil.WU_XING_ZHI[branch],
        "hidden_stems": hidden_stems,
        "stem_ten_god": (
            ("日主" if day else LunarUtil.SHI_SHEN[day_stem + stem]) if day_stem else None
        ),
        "branch_ten_gods": [LunarUtil.SHI_SHEN[day_stem + hidden] for hidden in hidden_stems]
        if day_stem
        else None,
        "nayin": LunarUtil.NAYIN[ganzhi],
        "void": LunarUtil.getXunKong(ganzhi),
        "growth_stage": growth_stage(day_stem, branch) if day_stem else None,
        "self_stage": growth_stage(stem, branch),
    }


def instant_pillars(
    local: datetime, *, late_zi: bool, split_zi: bool, longitude: float | None
) -> tuple[dict[str, str], datetime, Lunar]:
    effective = apparent_clock(local, longitude)
    local_chart = eight_char(effective, late_zi=late_zi)
    term_chart = eight_char(local.astimezone(TERM_ZONE))
    day_pillar = local_chart.getDay()
    branch = local_chart.getTimeZhi()
    # In the split-Zi convention the day pillar changes at midnight, while
    # the hour stem follows the coming day for the whole Zi double-hour.
    hour_day = (
        eight_char(effective, late_zi=True).getDay()
        if split_zi and effective.hour == 23
        else day_pillar
    )
    day_index = LunarUtil.GAN.index(hour_day[0]) - 1
    branch_index = LunarUtil.ZHI.index(branch) - 1
    return (
        {
            "year": term_chart.getYear(),
            "month": term_chart.getMonth(),
            "day": day_pillar,
            "hour": LunarUtil.GAN[(day_index % 5 * 2 + branch_index) % 10 + 1] + branch,
        },
        effective,
        term_chart.getLunar(),
    )


def minute_end(local: datetime) -> datetime:
    utc = local.astimezone(UTC)
    wall_minute = local.replace(second=0, microsecond=0, tzinfo=None)
    for seconds in range(59, 0, -1):
        candidate = (utc + timedelta(seconds=seconds)).astimezone(local.tzinfo)
        if candidate.replace(second=0, microsecond=0, tzinfo=None) == wall_minute:
            return candidate
    return local


def major_cycles(local: datetime | None, gender: str | None, term_cusp: bool) -> dict:
    if local is None or term_cusp:
        return {"status": "need_birth_time"}
    if gender not in ("male", "female"):
        return {"status": "need_gender"}
    chart = eight_char(local.astimezone(TERM_ZONE))
    yun = chart.getYun(1 if gender == "male" else 0, sect=2)
    start = yun.getStartSolar()
    return {
        "status": "ready",
        "direction": "forward" if yun.isForward() else "backward",
        "age": [yun.getStartYear(), yun.getStartMonth(), yun.getStartDay(), yun.getStartHour()],
        "periods": [
            {
                "ganzhi": cycle.getGanZhi(),
                "start": start.nextYear((index - 1) * 10).toYmdHms(),
                "end": start.nextYear(index * 10).toYmdHms(),
            }
            for index, cycle in enumerate(yun.getDaYun(11))
            if index > 0
        ],
    }


def build_bazi(
    birth: BirthInput,
    *,
    late_zi: bool = False,
    longitude: float | None = None,
    split_zi: bool = False,
    minute_precision: bool = False,
    gender: str | None = None,
) -> dict:
    day = solar_date(birth)
    zone = validate_zone(birth.timezone)
    clock = birth.birth_time
    if clock is not None and minute_precision:
        clock = clock.replace(second=0, microsecond=0)
    local = local_birth(birth, day, clock, zone) if clock is not None else None
    effective = None
    candidates: dict[str, list[str]] = {}
    terms = None
    options = {"late_zi": late_zi, "split_zi": split_zi, "longitude": longitude}
    ganzhi: dict[str, str | None]
    if local is not None:
        exact, effective, term_lunar = instant_pillars(local, **options)
        ganzhi = dict(exact)
        if minute_precision:
            latest, _, _ = instant_pillars(minute_end(local), **options)
            candidates = {
                name: [value, latest[name]]
                for name, value in exact.items()
                if value != latest[name]
            }
            for name in candidates:
                ganzhi[name] = None
        terms = (
            [
                {"name": term.getName(), "time": term.getSolar().toYmdHms()}
                for term in (term_lunar.getPrevJie(), term_lunar.getNextJie())
            ]
            if "month" not in candidates
            else None
        )
    else:
        start, end = birth_day_bounds(day, zone)
        term_charts = [eight_char(value.astimezone(TERM_ZONE)) for value in (start, end)]
        day_charts = [
            eight_char(apparent_clock(value, longitude), late_zi=late_zi) for value in (start, end)
        ]
        candidates = {
            "year": list(dict.fromkeys(item.getYear() for item in term_charts)),
            "month": list(dict.fromkeys(item.getMonth() for item in term_charts)),
            "day": list(dict.fromkeys(item.getDay() for item in day_charts)),
        }
        ganzhi = {
            name: values[0] if len(values) == 1 else None for name, values in candidates.items()
        }
        candidates = {name: values for name, values in candidates.items() if len(values) > 1}
        ganzhi["hour"] = None

    candidate_periods = []
    if candidates:
        left, right = (local, minute_end(local)) if local else birth_day_bounds(day, zone)
        first, last = int(left.timestamp()), int(right.timestamp())

        def uncertain_values(second):
            instant = datetime.fromtimestamp(second, zone)
            pillars, _, _ = instant_pillars(instant, **options)
            return {key: pillars[key] for key in candidates}

        while first <= last:
            values = uncertain_values(first)
            stop = last + 1
            if uncertain_values(last) != values:
                low, high = first + 1, last
                while low < high:
                    middle = (low + high) // 2
                    if uncertain_values(middle) == values:
                        low = middle + 1
                    else:
                        high = middle
                stop = low
            candidate_periods.append(
                {
                    "start": datetime.fromtimestamp(first, zone).isoformat(timespec="seconds"),
                    "end": datetime.fromtimestamp(stop, zone).isoformat(timespec="seconds"),
                    "pillars": values,
                }
            )
            first = stop

    day_stem = ganzhi["day"][0] if ganzhi["day"] else None
    chart = {
        name: pillar(value, day_stem, day=name == "day") if value else None
        for name, value in ganzhi.items()
    }
    counts = Counter(element for item in chart.values() if item for element in item["elements"])
    return {
        "solar_date": day.isoformat(),
        "timezone": birth.timezone,
        "time_known": local is not None,
        "solar_term_basis": "UTC+08:00",
        "day_boundary": "local_23" if late_zi else "local_midnight",
        "hour_stem_basis": "split_zi" if split_zi else "day_stem",
        "time_precision": ("minute" if minute_precision else "second") if local else "unknown",
        "clock_basis": "apparent_solar" if longitude is not None else "civil",
        "effective_time": effective.isoformat(timespec="seconds") if effective else None,
        "clock_shift_seconds": (
            round((effective - local.replace(tzinfo=None)).total_seconds())
            if local and effective
            else None
        ),
        "birth_utc": local.astimezone(UTC).isoformat(timespec="seconds") if local else None,
        "longitude": longitude,
        "month_terms": terms,
        "candidates": candidates,
        "candidate_periods": candidate_periods,
        "pillars": chart,
        "day_master": day_stem,
        "elements": {element: counts[element] for element in ELEMENTS},
        "major_cycles": major_cycles(local, gender, "year" in candidates or "month" in candidates),
    }
