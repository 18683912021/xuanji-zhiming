from datetime import date, timedelta
from functools import lru_cache
from importlib.metadata import version
from typing import Annotated

from fastapi import APIRouter, Query
from lunar_python import Solar

from app.core.errors import ApiError

router = APIRouter(prefix="/calendar", tags=["传统历法"])
SOURCE = {
    "name": "lunar-python",
    "version": version("lunar-python"),
    "url": "https://github.com/6tail/lunar-python",
    "basis": "UTC+08:00 公历自然日；日宜忌使用库的日级节月口径（sect=1）。",
}
EARLIEST = date(1901, 1, 1)
LATEST = date(2099, 12, 31)
MAX_DAYS = 366
ACTIVITIES = ("出行", "开市", "嫁娶", "会亲友", "入学", "祈福", "搬家")
# The last label is the editor-facing name for the library's dwelling-move entry.
ACTIVITY_KEYS = {activity: ("入宅" if activity == "搬家" else activity) for activity in ACTIVITIES}


def validate_date(day: date):
    if not EARLIEST <= day <= LATEST:
        raise ApiError(422, "unsupported_date", "传统历法查询范围为 1901 至 2099 年。")


@lru_cache(maxsize=768)
def daily_almanac(day: date) -> dict:
    lunar = Solar.fromYmd(day.year, day.month, day.day).getLunar()
    return {
        "date": day.isoformat(),
        "lunar": lunar.getMonthInChinese() + "月" + lunar.getDayInChinese(),
        "year_pillar": lunar.getYearInGanZhiByLiChun(),
        "month_pillar": lunar.getMonthInGanZhi(),
        "day_pillar": lunar.getDayInGanZhi(),
        "yi": lunar.getDayYi(sect=1),
        "ji": lunar.getDayJi(sect=1),
        "clash": lunar.getDayChongDesc(),
        "sha": lunar.getDaySha(),
        "directions": [
            {"name": "喜神", "value": lunar.getDayPositionXiDesc()},
            {"name": "福神", "value": lunar.getDayPositionFuDesc()},
            {"name": "财神", "value": lunar.getDayPositionCaiDesc()},
            {"name": "阳贵神", "value": lunar.getDayPositionYangGuiDesc()},
            {"name": "阴贵神", "value": lunar.getDayPositionYinGuiDesc()},
        ],
    }


@router.get("/almanac")
def almanac(day: date) -> dict:
    validate_date(day)
    lunar = Solar.fromYmd(day.year, day.month, day.day).getLunar()
    return {
        **daily_almanac(day), "source": SOURCE,
        "hours": [
            {"pillar": clock.getGanZhi(), "start": clock.getMinHm(), "end": clock.getMaxHm(),
             "yi": clock.getYi(), "ji": clock.getJi(), "clash": clock.getChongDesc(), "sha": clock.getSha()}
            for clock in lunar.getTimes()
        ],
    }


@router.get("/auspicious/options")
def auspicious_options() -> dict:
    return {"activities": list(ACTIVITIES), "max_days": MAX_DAYS, "source": SOURCE}


@router.get("/auspicious")
def auspicious(
    start: date,
    end: date,
    activity: str,
    weekends_only: bool = False,
    offset: Annotated[int, Query(ge=0, le=MAX_DAYS)] = 0,
    limit: Annotated[int, Query(ge=1, le=30)] = 15,
) -> dict:
    validate_date(start)
    validate_date(end)
    if activity not in ACTIVITY_KEYS:
        raise ApiError(422, "unknown_activity", "请选择列表中的传统事项。")
    days = (end - start).days + 1
    if not 1 <= days <= MAX_DAYS:
        raise ApiError(422, "invalid_search_range", f"请选择正序且最多 {MAX_DAYS} 天的查询区间。")
    key = ACTIVITY_KEYS[activity]
    items = []
    excluded = {"weekday": 0, "taboo": 0, "not_listed": 0}
    for step in range(days):
        day = start + timedelta(days=step)
        if weekends_only and day.weekday() < 5:
            excluded["weekday"] += 1
            continue
        row = daily_almanac(day)
        if key in row["ji"]:
            excluded["taboo"] += 1
        elif key not in row["yi"]:
            excluded["not_listed"] += 1
        else:
            items.append({
                "date": row["date"], "lunar": row["lunar"], "day_pillar": row["day_pillar"],
                "clash": row["clash"], "sha": row["sha"],
                "matched": [f"宜{key}", "未列入该事项的日忌"] + (["周末"] if weekends_only else []),
            })
    return {
        "items": items[offset:offset + limit], "total": len(items),
        "next_offset": offset + limit if offset + limit < len(items) else None,
        "excluded": excluded, "source": SOURCE, "activity": activity, "activity_key": key,
    }
