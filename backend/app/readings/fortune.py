import json
from calendar import monthrange
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from app.core.errors import ApiError
from app.readings.astro import SIGN_IDS
from app.readings.solar_fortune import VERSION as REFERENCE_VERSION
from app.readings.solar_fortune import solar_reference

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
    "general": "综合", "work": "事业", "study": "学业", "love": "感情", "single": "单身",
    "partner": "有伴", "wealth": "财运", "health": "健康", "social": "人际",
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
STAGE_GUIDANCE = {
    "upcoming": ("尚未开始", "先确定想观察的一件事，等这一期开始后再看实际变化。"),
    "opening": ("刚开始", "先选一个做得到的起点，把要检查的结果写下来。"),
    "building": ("进行中", "回看第一轮做过的尝试，优先继续已经有进展的一项。"),
    "midway": ("已过半", "对照期初的目标，选一项仍来得及完成的事，把时间留给它。"),
    "closing": ("临近收尾", "先收尾最值得交代的一件事，再标记一项可以留到下期的安排。"),
    "past": ("已结束", "回看这一期实际完成了什么，记下一条下次还用得上的经验。"),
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


def period_stage(cycle: FortuneCycle, start: date, end: date, current: date) -> dict | None:
    if cycle == "day":
        return None
    duration = (end - start).days + 1
    elapsed = max(0, min(duration, (current - start).days + 1))
    if current < start:
        key = "upcoming"
    elif current > end:
        key = "past"
    elif duration - elapsed < {"week": 3, "month": 7, "year": 35}[cycle]:
        key = "closing"
    elif elapsed * 2 >= duration:
        key = "midway"
    elif elapsed * 4 <= duration:
        key = "opening"
    else:
        key = "building"
    label, advice = STAGE_GUIDANCE[key]
    return {"key": key, "label": label, "advice": advice, "elapsed": elapsed, "duration": duration}


def fortune_for(sign: str, period: FortunePeriod, *,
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
        "stage": period_stage(cycle, start, end, local_day),
    }
    previous = max((day for (entry_sign, entry_cycle, day), editions in EDITIONS.items()
                    if entry_sign == sign and entry_cycle == cycle and day < start
                    and any(published_at <= now for published_at, _ in editions)), default=None)
    if revision is not None and latest is None:
        return unavailable_edition(content)

    reference = solar_reference(sign, cycle, start, end, timezone)
    fields = {**reference["fields"], **(latest["sections"] if latest else {})}
    cultural = reference_culture(sign, start, latest.get("cultural") if latest else None)
    details = {
        "summary": fields["general"], "relationship": fields.get("love") or fields["partner"],
        "overall_stars": reference["overall_stars"],
        "sections": [{"id": key, "title": title, "content": fields[key]}
                     for key, title in SECTION_TITLES.items() if fields.get(key)],
        "cultural": cultural, "previous_published_start": previous,
    }
    if latest:
        return {
            **content, **details, "availability": "published", "content_kind": "period_editorial",
            "source": catalog["source"], "content_version": f"{start.isoformat()}-r{latest['revision']}",
            "published_at": latest["published_at"], "revision": latest["revision"],
            "action": latest.get("action") or fields["general"],
            "review_points": latest.get("review_points", []), "primary_topic": latest.get("primary_topic"),
            "basis": (
                f"编辑稿围绕「{SIGN_LENSES[sign]}」和{CYCLE_LENSES[cycle]}整理。"
                f"星级和编辑稿未覆盖的栏目采用同一期星历。{reference['basis']}"
            ),
        }
    return {
        **content, **details, "availability": "reference", "content_kind": "transit_theme",
        "source": "命盘说-万象有解星座参考", "content_version": REFERENCE_VERSION,
        "action": reference["action"], "basis": reference["basis"],
    }


def unavailable_edition(data: dict) -> dict:
    coordinates = ("sign", "period", "cycle", "anchor", "date", "start_date", "end_date", "timezone", "stage")
    return {
        **{key: data[key] for key in coordinates},
        "availability": "missing", "content_kind": "base_editorial", "source": "",
        "content_version": "", "summary": "", "relationship": "", "sections": [], "cultural": {},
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
COLOR_SWATCHES = {
    "暖杏": "#e2b48e", "松烟青": "#698d89", "烟紫": "#a28bab", "琥珀金": "#d5a354",
    "苔绿": "#879362", "玫瑰褐": "#b77b85", "米白": "#e5d5b6", "墨蓝": "#5d789c",
}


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


def reference_culture(sign: str, start: date, fields: dict | None) -> dict:
    seed = start.toordinal() + SIGN_IDS.index(sign) * 3
    colors = tuple(COLOR_SWATCHES)
    reference = {"color": colors[seed % len(colors)], "number": seed % 9 + 1}
    return culture_for(sign, start, {**reference, **(fields or {})})
