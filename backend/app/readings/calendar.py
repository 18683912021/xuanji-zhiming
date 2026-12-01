import json
from calendar import monthrange
from datetime import UTC, date, datetime, time, timedelta, timezone
from functools import lru_cache
from importlib.metadata import version
from pathlib import Path
from zoneinfo import ZoneInfo

from lunar_python import Solar

from app.readings.astro import VERSION as EPHEMERIS_VERSION
from app.readings.astro import lunar_geometry, moon_phase
from app.readings.calendar_sky import sky_events_utc
from app.readings.rules import calendar_day

LUNAR_VERSION = version("lunar-python")
PHASES = ("朔（新月）", "上弦", "望（满月）", "下弦")
TERM_ALIASES = {
    "DA_XUE": "大雪", "DONG_ZHI": "冬至", "XIAO_HAN": "小寒", "DA_HAN": "大寒",
    "LI_CHUN": "立春", "YU_SHUI": "雨水", "JING_ZHE": "惊蛰",
}
LUNAR_SOURCE = {
    "name": "Lunar 中国农历", "version": LUNAR_VERSION,
    "url": "https://github.com/6tail/lunar-python",
}
EVENT_SOURCES = {
    "phase": {
        "name": "pyephemera 日月视黄经差求根", "version": EPHEMERIS_VERSION,
        "url": "https://pypi.org/project/pyephemera/0.4.1/",
        "reference": "https://www.hko.gov.hk/en/gts/astronomy/Moon_Phase.htm",
    },
    "term": {
        **LUNAR_SOURCE, "name": "Lunar 节气时刻（原表 UTC+08:00）",
        "reference": "https://www.hko.gov.hk/en/gts/time/24solarterms.htm",
    },
}
for kind, label in {"aspect": "星体间视黄经差求根", "ingress": "星体跨黄道 30° 边界", "station": "黄经速度变号"}.items():
    EVENT_SOURCES[kind] = {"name": "pyephemera · 回归黄道 · " + label, "version": EPHEMERIS_VERSION,
                           "url": "https://pypi.org/project/pyephemera/0.4.1/"}

with Path(__file__).with_name("calendar_holidays.json").open(encoding="utf-8") as file:
    HOLIDAYS = json.load(file)
HOLIDAY_SOURCES = [
    {"year": int(year), **schedule["source"]} for year, schedule in sorted(HOLIDAYS.items())
]


def holiday_on(day: date) -> dict | None:
    schedule = HOLIDAYS.get(str(day.year))
    if not schedule:
        return None
    key = day.isoformat()[5:]
    if name := schedule["workdays"].get(key):
        return {"kind": "work", "name": name}
    for name, start, end in schedule["holidays"]:
        if start <= key <= end:
            return {"kind": "holiday", "name": name}
    return None


def end_of_month(first: date) -> date:
    return first + timedelta(days=monthrange(first.year, first.month)[1])


def phase_root(left: datetime, right: datetime, origin: float, distance: float) -> datetime:
    while right - left > timedelta(seconds=1):
        centre = left + (right - left) / 2
        angle, _ = lunar_geometry(centre)
        if (angle - origin) % 360 < distance:
            left = centre
        else:
            right = centre
    return left + (right - left) / 2


@lru_cache(maxsize=96)
def phases_utc(year: int, month: int) -> tuple[tuple[datetime, str], ...]:
    first = date(year, month, 1)
    left = datetime.combine(first, time.min, UTC)
    end = datetime.combine(end_of_month(first), time.min, UTC)
    origin, _ = lunar_geometry(left)
    results = []
    # In six hours the Moon gains much less than the 90° between principal phases.
    while left < end:
        right = left + timedelta(hours=6)
        angle, _ = lunar_geometry(right)
        target = (int(origin // 90) + 1) % 4
        distance = (target * 90 - origin) % 360
        if distance <= (angle - origin) % 360:
            results.append((phase_root(left, right, origin, distance), PHASES[target]))
        left, origin = right, angle
    return tuple(results)


@lru_cache(maxsize=24)
def terms_utc(year: int) -> tuple[tuple[datetime, str], ...]:
    table = Solar.fromYmd(year, 7, 1).getLunar().getJieQiTable()
    china_calendar = timezone(timedelta(hours=8))
    return tuple(sorted(
        (datetime.fromisoformat(solar.toYmdHms()).replace(tzinfo=china_calendar).astimezone(UTC),
         TERM_ALIASES.get(name, name))
        for name, solar in table.items() if solar.getYear() == year
    ))


def wire_event(instant: datetime, name: str, kind: str, zone: ZoneInfo, key: str = '') -> dict:
    utc = (instant + timedelta(microseconds=500_000)).replace(microsecond=0)
    local = utc.astimezone(zone)
    return {
        "id": f"{kind}-{utc:%Y%m%dT%H%M%SZ}" + (f"-{key}" if key else ""), "kind": kind, "name": name,
        "utc": utc.isoformat(), "local": local.isoformat(), "date": local.date().isoformat(),
        "precision": "minute", "source": EVENT_SOURCES[kind],
    }


@lru_cache(maxsize=96)
def astronomical_month(year: int, month: int, zone: ZoneInfo, timeline: bool = False) -> tuple[dict, ...]:
    first = date(year, month, 1)
    end = end_of_month(first)
    utc_first = datetime.combine(first, time.min, zone).astimezone(UTC).date().replace(day=1)
    utc_end = (datetime.combine(end, time.min, zone).astimezone(UTC) - timedelta(microseconds=1)).date().replace(day=1)
    items = []
    while utc_first <= utc_end:
        items.extend(wire_event(instant, name, "phase", zone) for instant, name in phases_utc(utc_first.year, utc_first.month))
        if timeline:
            items.extend(wire_event(instant, name, kind, zone, key)
                         for instant, kind, key, name in sky_events_utc(utc_first.year, utc_first.month))
        utc_first = end_of_month(utc_first)
    for term_year in (year - 1, year, year + 1):
        items.extend(wire_event(instant, name, "term", zone) for instant, name in terms_utc(term_year))
    month_key = first.isoformat()[:7]
    distinct = {item["id"]: item for item in items if item["date"][:7] == month_key}
    return tuple(sorted(distinct.values(), key=lambda item: (item["utc"], item["id"])))


def calendar_month(year: int, month: int, zone: ZoneInfo, timeline: bool = False) -> dict:
    first = date(year, month, 1)
    days = [first.replace(day=number) for number in range(1, monthrange(year, month)[1] + 1)]
    return {
        "month": first.isoformat()[:7], "timezone": zone.key,
        "lunar_source": LUNAR_SOURCE, "holiday_source": HOLIDAYS.get(str(year), {}).get("source"),
        "holiday_sources": HOLIDAY_SOURCES,
        "events": astronomical_month(year, month, zone, timeline),
        "days": [{"date": day.isoformat(), **calendar_day(day), "holiday": holiday_on(day)} for day in days],
    }


def calendar_detail(day: date, zone: ZoneInfo, timeline: bool = False) -> dict:
    return {
        "date": day.isoformat(), **calendar_day(day),
        "moon_phase": moon_phase(day, zone.key),
        "events": [item for item in astronomical_month(day.year, day.month, zone, timeline) if item["date"] == day.isoformat()],
        "holiday": holiday_on(day), "holiday_source": HOLIDAYS.get(str(day.year), {}).get("source"),
        "holiday_sources": HOLIDAY_SOURCES,
        "lunar_source": LUNAR_SOURCE,
    }


def calendar_terms(year: int, zone: ZoneInfo) -> dict:
    items = [wire_event(instant, name, "term", zone)
             for term_year in (year - 1, year, year + 1) for instant, name in terms_utc(term_year)]
    return {"year": year, "timezone": zone.key, "events": [item for item in items if item["date"][:4] == str(year)]}
