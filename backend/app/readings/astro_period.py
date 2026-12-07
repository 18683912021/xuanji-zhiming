from calendar import monthrange
from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, model_validator

from app.core.beijing_time import BEIJING_TIME_ZONE
from app.core.errors import ApiError
from app.readings.astro import body_definitions
from app.readings.astro_transit import VERSION as TRANSIT_VERSION
from app.readings.astro_transit import upcoming_aspects
from app.readings.bazi import birth_day_bounds, validate_zone
from app.readings.fortune_index import reference_index
from app.readings.personal_daily import ORB, daily_events, day_bounds
from app.readings.rules import signs
from app.readings.solar_fortune import solar_reference

VERSION = "personal-transit-period-3"
type Period = Literal["week", "month", "year"]
FULL_YEAR_PLANETS = frozenset(("JUPITER", "SATURN", "URANUS", "NEPTUNE", "PLUTO"))
THEMES = {
    "sun": ("日常重心", "挑一件值得优先完成的事。"),
    "moon": ("情绪与休息", "给自己留出一段可以休息的时间。"),
    "mercury": ("沟通与计划", "选一项需要澄清的信息，写下来再沟通。"),
    "venus": ("关系与取舍", "留意哪项约定值得再商量一次。"),
    "mars": ("行动与节奏", "挑一个今天能推进的小步骤。"),
    "jupiter": ("学习与尝试", "把想尝试的事缩小到一次可完成的练习。"),
    "saturn": ("责任与边界", "确认一项责任的时间和范围。"),
}


class PeriodInput(BaseModel):
    date: date
    period: Period = "week"
    timezone: Annotated[str, Field(max_length=64)] = BEIJING_TIME_ZONE
    profile_id: UUID | None = None
    natal_id: UUID | None = None
    source_revision: Annotated[str, Field(max_length=64)] | None = None

    @model_validator(mode="after")
    def valid_request(self):
        if not 1901 <= self.date.year <= 2099:
            raise ValueError("个人行运查询范围为 1901 至 2099 年。")
        if self.profile_id and self.natal_id:
            raise ValueError("请选择一份档案或一张本命盘。")
        validate_zone(self.timezone)
        return self


def month_start(day: date) -> date:
    return day.replace(day=1)


def next_month(day: date) -> date:
    return month_start(day) + timedelta(days=monthrange(day.year, day.month)[1])


def period_bounds(day: date, period: Period) -> tuple[date, date]:
    if period == "week":
        start = day - timedelta(days=day.weekday())
        return start, start + timedelta(days=7)
    if period == "month":
        return month_start(day), next_month(day)
    return day.replace(month=1, day=1), day.replace(year=day.year + 1, month=1, day=1)


def sections(start: date, end: date, period: Period):
    current = start
    while current < end:
        if period == "year":
            finish = next_month(current)
        elif period == "month":
            finish = current + timedelta(days=7 - current.weekday())
        else:
            finish = current + timedelta(days=1)
        finish = min(finish, end)
        yield current, finish
        current = finish


@lru_cache(maxsize=192)
def scan_week(start: date, zodiac: str, extras: bool, node: str, bodies: tuple, slow_only: bool) -> tuple[dict, ...]:
    definitions = body_definitions(extras, node)
    if slow_only:
        definitions = {key: value for key, value in definitions.items() if key in FULL_YEAR_PLANETS}
    natal = [{"id": key, "name": name, "longitude": longitude} for key, name, longitude in bodies]
    return tuple(upcoming_aspects(datetime.combine(start, time.min, UTC), 7, zodiac, definitions, natal))


def order_event(event: dict):
    return (0 if event["first"] in ("jupiter", "saturn", "uranus", "neptune", "pluto") else 1,
            0 if event["second"] in ("sun", "moon") else 1,
            0 if event["angle"] in (0, 90, 180) else 1,
            event["exact_at"], event["orb"], event["first"], event["second"], event["angle"])


def local_start(day: date, zone) -> datetime:
    # A political offset change can skip a civil day. Use the next represented instant for period boundaries.
    from pydantic_core import PydanticCustomError

    for offset in (0, 1):
        try:
            return birth_day_bounds(day + timedelta(days=offset), zone)[0].astimezone(UTC)
        except PydanticCustomError:
            continue
    raise ApiError(422, "invalid_period_boundary", "所选时区的日期边界不可用，请更换日期。")


def exact_events(start, end, zone, natal, slow_only):
    bodies = tuple((item["id"], item["name"], item["longitude"]) for item in natal["planets"])
    extras = len(bodies) > 10
    node = natal.get("node_type") or "true"
    week = start.date() - timedelta(days=start.weekday())
    events = {}
    while datetime.combine(week, time.min, UTC) < end:
        for event in scan_week(week, natal["zodiac"], extras, node, bodies, slow_only):
            stamp = datetime.fromisoformat(event["exact_at"])
            if start <= stamp < end:
                local = stamp.astimezone(zone)
                key = (event["first"], event["second"], event["angle"], event["exact_at"])
                events[key] = {**event, "local": local.isoformat(timespec="seconds"), "date": local.date().isoformat()}
        week += timedelta(days=7)
    return sorted(events.values(), key=order_event)


def selected_event_facts(event, timezone, zone, natal):
    start, end = day_bounds(date.fromisoformat(event["date"]), timezone)
    key = "~".join(str(event[field]) for field in ("first", "second", "angle", "exact_at"))
    matching, _ = daily_events(start, end, zone, natal, key, focus_only=True)
    if not matching:
        return event
    return {**event, "day_marks": matching[0]["marks"], "window_orb": ORB}


def _chart_reference(natal: dict, period: Period, start: date, end: date, zone: ZoneInfo) -> dict:
    sun = next(body for body in natal["planets"] if body["id"] == "sun")
    if sun["sign"] is None:
        candidates = "与".join(signs[item]["name"] for item in sun["range"]["signs"])
        return {
            "theme": "出生日期落在星座交界",
            "focus": f"出生当天的太阳星座可能是{candidates}。补出生时刻后可确认星座，并查看个人相位。",
            "note": "按档案的出生日期查看当天太阳走过的范围。",
        }

    name = signs[sun["sign"]]["name"]
    reference = solar_reference(sun["sign"], period, start, end, zone)
    scope = "所选期间暂无入选个人相位" if natal["mode"] == "timed" else "按已确认的太阳星座参考"
    return {
        "theme": reference["action"],
        "focus": reference["fields"]["general"],
        "note": f"{scope}。档案确认太阳在{name}。{reference['basis']}",
    }


def build_period(payload: PeriodInput, natal: dict, subject: dict) -> dict:
    zone = validate_zone(payload.timezone)
    start, end = period_bounds(payload.date, payload.period)
    start, end = max(start, date(1901, 1, 1)), min(end, date(2100, 1, 1))
    utc_start, utc_end = local_start(start, zone), local_start(end, zone)
    if utc_start >= utc_end:
        raise ApiError(422, "skipped_analysis_day", "分析时区跳过了这一天，请选择附近日期。")

    date_only = natal["mode"] == "date"
    slow_only = payload.period == "year"
    events = [] if date_only else exact_events(utc_start, utc_end, zone, natal, slow_only)
    index = reference_index(events, natal, start=utc_start.isoformat(), end=utc_end.isoformat(),
                            source="年度木星至冥王星的精确相位" if slow_only else "本期五种主要精确相位", exact=True)
    focus = next(iter(events), None)
    if focus:
        theme, action = THEMES.get(focus["second"], ("习惯与变化", "记下一处想继续观察的变化。"))
        summary = f"行运{focus['transit_name']}与本命{focus['natal_name']}{focus['name']}，可从{theme}切入。"
    else:
        reference = _chart_reference(natal, payload.period, start, end - timedelta(days=1), zone)
        theme, action, summary = reference["theme"], reference["focus"], reference["note"]

    facts = {}

    def illustrate(event):
        key = (event["first"], event["second"], event["angle"], event["exact_at"])
        if key not in facts:
            facts[key] = selected_event_facts(event, payload.timezone, zone, natal)
        return facts[key]

    groups = []
    for first, last in sections(start, end, payload.period):
        subset = [event for event in events if first.isoformat() <= event["date"] < last.isoformat()]
        groups.append({"start": first.isoformat(), "end": (last - timedelta(days=1)).isoformat(),
                       "count": len(subset), "events": [illustrate(event) for event in subset[:1 if slow_only else 3]]})

    return {
        "version": VERSION, "ephemeris_version": TRANSIT_VERSION, "date": payload.date.isoformat(),
        "period": payload.period, "start": start.isoformat(), "end": (end - timedelta(days=1)).isoformat(),
        "timezone": payload.timezone, "utc_start": utc_start.isoformat(), "utc_end": utc_end.isoformat(),
        "previous": (start - timedelta(days=1)).isoformat() if start > date(1901, 1, 1) else None,
        "next": end.isoformat() if end <= date(2099, 12, 31) else None,
        "subject": subject, "natal": natal, "theme": theme, "summary": summary, "action": action,
        "count": len(events), "events": [illustrate(event) for event in events[:3]], "sections": groups, "index": index,
        "scope": ("按木星至冥王星筛选年度重点，完整短期事件请逐月或按日查看。"
                  if slow_only else "按五种主要相位搜索精确时刻。每段显示最多三条重点。"),
    }
