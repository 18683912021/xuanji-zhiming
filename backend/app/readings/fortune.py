import json
from calendar import monthrange
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from app.core.errors import ApiError

type FortunePeriod = Literal["today", "tomorrow", "week", "month", "year"]
type FortuneCycle = Literal["day", "week", "month", "year"]

with Path(__file__).with_name("fortune_editorial.json").open(encoding="utf-8") as file:
    catalog = json.load(file)

EDITIONS = {}
for edition in catalog["editions"]:
    if edition.get("status", "published") != "published":
        continue
    key = (edition["sign"], edition["cycle"], date.fromisoformat(edition["start"]))
    EDITIONS.setdefault(key, []).append((datetime.fromisoformat(edition["published_at"]), edition))

SECTION_TITLES = {
    "general": "综合", "love": "爱情", "social": "人际", "work": "工作与学习", "wealth": "财富观察",
}
SIGN_LENSES = {
    "aries": "行动与开始", "taurus": "稳定与积累", "gemini": "信息与交流",
    "cancer": "照顾与安全感", "leo": "表达与创造", "virgo": "整理与检验",
    "libra": "协商与平衡", "scorpio": "信任与界限", "sagittarius": "探索与学习",
    "capricorn": "责任与长期投入", "aquarius": "创新与协作", "pisces": "共情与想象",
}
CYCLE_LENSES = {
    "day": "当天可以试的一件小事", "week": "一周内能检查的进展",
    "month": "一个月内可调整的习惯与安排", "year": "可回顾的长期选择与节奏",
}


def window(anchor: date, period: FortunePeriod) -> tuple[FortuneCycle, date, date]:
    if period == "tomorrow":
        day = anchor + timedelta(days=1)
        return "day", day, day
    if period == "week":
        start = anchor - timedelta(days=anchor.weekday())
        return "week", start, start + timedelta(days=6)
    if period == "month":
        return "month", anchor.replace(day=1), anchor.replace(day=monthrange(anchor.year, anchor.month)[1])
    if period == "year":
        return "year", date(anchor.year, 1, 1), date(anchor.year, 12, 31)
    return "day", anchor, anchor


def fortune_for(sign: str, base: dict, base_version: str, period: FortunePeriod, *,
                day: date | None, timezone: ZoneInfo, now: datetime, revision: int | None = None) -> dict:
    local_day = now.astimezone(timezone).date()
    anchor = day or local_day
    if not 1901 <= anchor.year <= 2099:
        raise ApiError(422, "unsupported_date", "运势查询范围为 1901 至 2099 年。")
    cycle, start, end = window(anchor, period)
    latest = max(
        (entry for published_at, entry in EDITIONS.get((sign, cycle, start), ())
         if published_at <= now and (revision is None or entry["revision"] == revision)),
        key=lambda entry: entry["revision"], default=None,
    )
    content = {
        "sign": sign, "period": period, "cycle": cycle, "anchor": anchor, "date": start,
        "start_date": start, "end_date": end, "timezone": timezone.key,
    }
    if latest:
        fields = latest["sections"]
        return {
            **content, "availability": "published", "content_kind": "period_editorial",
            "source": catalog["source"], "content_version": f"{start.isoformat()}-r{latest['revision']}",
            "published_at": latest["published_at"], "revision": latest["revision"],
            "summary": fields["general"], "relationship": fields.get("love", ""),
            "action": latest.get("action") or fields["general"],
            "review_points": latest.get("review_points", []),
            "primary_topic": latest.get("primary_topic"),
            "basis": f"以太阳星座在占星文化中常见的「{SIGN_LENSES[sign]}」为切入点，围绕{CYCLE_LENSES[cycle]}组织建议。",
            "sections": [{"id": key, "title": title, "content": fields[key]}
                         for key, title in SECTION_TITLES.items() if fields.get(key)],
            "cultural": culture_for(sign, start, latest.get("cultural")) if cycle == "day" else latest.get("cultural", {}),
        }
    previous = max((day for (entry_sign, entry_cycle, day), editions in EDITIONS.items()
                    if entry_sign == sign and entry_cycle == cycle and day < start
                    and any(published_at <= now for published_at, _ in editions)), default=None)
    return {
        **content, "availability": "missing", "content_kind": "base_editorial",
        "source": "命盘说-万象有解星座基础图鉴", "content_version": base_version,
        "summary": base["prompt"], "relationship": base["relationship"],
        "sections": [
            {"id": "general", "title": "基础观察", "content": base["prompt"]},
            {"id": "social", "title": "关系观察", "content": base["relationship"]},
        ],
        "cultural": {}, "previous_published_start": previous,
    }

# Site editorial correspondences. These are cultural references for a confirmed
# solar sign and are independent of the ephemeris and the person's score.
CULTURE_VERSION = "zodiac-culture-v1"
CULTURAL_OBJECTS = {
    "aries": ("金盏花", "红玉髓"), "taurus": ("山茶花", "东陵石"),
    "gemini": ("铃兰", "黄水晶"), "cancer": ("栀子", "月光石"),
    "leo": ("向日葵", "虎眼石"), "virgo": ("白雏菊", "苔纹玛瑙"),
    "libra": ("洋桔梗", "粉晶"), "scorpio": ("蜀葵", "石榴石"),
    "sagittarius": ("鸢尾", "青金石"), "capricorn": ("蜡梅", "烟晶"),
    "aquarius": ("风信子", "萤石"), "pisces": ("睡莲", "紫水晶"),
}
COLOR_SWATCHES = {"暖杏": "#e2b48e", "松烟青": "#698d89", "烟紫": "#a28bab", "琥珀金": "#d5a354", "苔绿": "#879362"}


def culture_for(sign: str | None, day: date, fields: dict | None = None) -> dict:
    if sign not in CULTURAL_OBJECTS:
        return {}
    flower, stone = CULTURAL_OBJECTS[sign]
    fields = fields or {}
    color = fields.get("color")
    values = {"flower": flower, "stone": stone, "source": "命盘说-万象有解星座文化条目",
              "version": CULTURE_VERSION, "sign": sign, "date": day.isoformat(), **fields}
    if color in COLOR_SWATCHES:
        values["color_hex"] = COLOR_SWATCHES[color]
    return values


def daily_culture(sign: str | None, day: date, now: datetime) -> dict:
    editions = EDITIONS.get((sign, "day", day), ())
    latest = max((entry for at, entry in editions if at <= now), key=lambda entry: entry["revision"], default=None)
    return culture_for(sign, day, latest.get("cultural") if latest else None)
