from datetime import UTC, datetime, timedelta
from functools import lru_cache
from math import ceil
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, NaiveDatetime, model_validator

from app.core.errors import ApiError
from app.readings.astro import (
    ASPECTS,
    NATAL_VERSION,
    AstroInput,
    aspect_between,
    body_definitions,
    compute_positions,
    display_degree,
    julian_day,
    planetary_position,
    signed_delta,
    zodiac_frame,
)
from app.readings.bazi import local_candidates, validate_zone

VERSION = "ephemera-0.4.1-transit-v2"
EXACT_DEGREES = 0.00003


class TransitInput(BaseModel):
    source_transit_id: UUID | None = None
    natal_id: UUID | None = None
    natal_input: AstroInput | None = None
    sample_natal: bool = False
    zodiac: Literal["tropical", "sidereal"] = "tropical"
    instant: AwareDatetime | None = None
    local: NaiveDatetime | None = None
    timezone: Annotated[str, Field(max_length=64)] = "Asia/Shanghai"
    fold: Literal[0, 1] | None = None
    days: Annotated[int, Field(ge=0, le=7)] = 0
    orb: Annotated[float, Field(ge=0.25, le=6)] = 3

    def moment(self) -> datetime:
        zone = validate_zone(self.timezone)
        if self.instant is not None:
            return self.instant.astimezone(zone)
        assert self.local is not None
        candidates = local_candidates(self.local, zone)
        if not candidates:
            raise ApiError(422, "transit_skipped_time", "所选时刻落在夏令时跳过的区间，请改选其他时刻。")
        if len(candidates) > 1 and self.fold is None:
            raise ApiError(422, "transit_repeated_time", "该当地时刻出现两次，请选择第一次出现或第二次出现。")
        return next((item for item in candidates if item.fold == self.fold), candidates[0])

    @model_validator(mode="after")
    def validate_time(self):
        if sum((self.source_transit_id is not None, self.natal_id is not None, self.natal_input is not None, self.sample_natal)) > 1:
            raise ValueError("请只选一份行运所对应的本命盘。")
        if (self.instant is None) == (self.local is None):
            raise ValueError("请指定一个 UTC 瞬间或当地日期与时间。")
        local = self.moment()
        if not 1901 <= local.year <= 2099 or (local + timedelta(days=self.days)).year > 2099:
            raise ApiError(422, "transit_outside_range", "行运查询范围为 1901 至 2099 年，请调整日期或搜索天数。")
        return self


def aspect_offsets(angle: int) -> tuple[int, ...]:
    return (angle,) if angle in (0, 180) else (angle, -angle)


def bisect_zero(read, start: float, end: float) -> float:
    at_start = read(start)
    for _ in range(31):
        middle = (start + end) / 2
        if read(middle) * at_start > 0:
            start = middle
        else:
            end = middle
    return (start + end) / 2


def active_aspects(moving, natal, limit, before, after):
    links = []
    for item in moving:
        key = item["id"]
        for base in natal:
            separation, angle, name, orb = aspect_between(item["longitude"], base["longitude"])
            if orb > limit:
                continue
            target = min((base["longitude"] + offset for offset in aspect_offsets(angle)),
                         key=lambda value: abs(signed_delta(item["longitude"], value)))
            previous = abs(signed_delta(before[key], target))
            following = abs(signed_delta(after[key], target))
            change = following - previous
            phase = ("exact" if orb <= EXACT_DEGREES else "applying" if change < -1e-7
                     else "separating" if change > 1e-7 else "stationary")
            links.append({"id": f"{key}:{base['id']}:{angle}", "first": key, "second": base["id"],
                          "angle": angle, "name": name, "phase": phase,
                          "separation": round(separation, 6), "orb": round(orb, 6)})
    return sorted(links, key=lambda item: (item["orb"], item["id"]))


def crossing_times(read, target: float, points: list[float]):
    def residual(instant):
        return signed_delta(read(instant)[0], target)

    previous = None
    tolerance = 1e-8
    for a, b in zip(points, points[1:]):
        start, end = residual(a), residual(b)
        if start * end < 0 and abs(end - start) < 180:
            exact = bisect_zero(residual, a, b)
        elif abs(start) <= tolerance:
            exact = a
        elif abs(end) <= tolerance:
            exact = b
        else:
            continue
        if previous is None or (exact - previous) * 86400 > 0.5:
            yield exact
            previous = exact


def active_windows(read, target: float, points: list[float], limit: float = 3) -> list[tuple[float, float]]:
    crossings = sorted({point for edge in (target - limit, target + limit)
                        for point in crossing_times(read, edge, points)
                        if points[0] < point < points[-1]})
    windows = []
    bounds = [points[0], *crossings, points[-1]]
    for first, last in zip(bounds, bounds[1:]):
        if abs(signed_delta(read((first + last) / 2)[0], target)) > limit:
            continue
        if windows and windows[-1][1] == first:
            windows[-1] = (windows[-1][0], last)
        else:
            windows.append((first, last))
    return windows


def transit_tracks(start: float, end: float, zodiac: str, definitions):
    intervals = max(1, ceil((end - start) * 12))
    checkpoints = [start + (end - start) * step / intervals for step in range(intervals + 1)]

    @lru_cache(maxsize=256)
    def frame(moment: float):
        return zodiac_frame(moment, zodiac == "sidereal")

    for key, name in definitions.items():
        @lru_cache(maxsize=8000)
        def read(moment: float, body: str = key):
            return planetary_position(body, moment, *frame(moment))

        split = []
        for a, b in zip(checkpoints, checkpoints[1:]):
            split.append(a)
            if read(a)[1] * read(b)[1] < 0:
                split.append(bisect_zero(lambda value: read(value)[1], a, b))
        split.append(checkpoints[-1])
        yield key, name, read, split


def upcoming_aspects(start: datetime, days: int, zodiac: str, definitions, natal) -> list[dict]:
    first = julian_day(start)
    result = []
    for key, name, read, split in transit_tracks(first, first + days, zodiac, definitions):
        for body in natal:
            for angle, label in ASPECTS:
                for offset in aspect_offsets(angle):
                    for moment in crossing_times(read, body["longitude"] + offset, split):
                        stamp = start + timedelta(days=moment - first)
                        longitude, speed = read(moment)
                        exact, _, _, _ = aspect_between(longitude, body["longitude"])
                        result.append({
                            "first": key.lower(), "second": body["id"], "transit_name": name,
                            "natal_name": body["name"], "angle": angle, "name": label,
                            "exact_at": stamp.isoformat(timespec="milliseconds"),
                            "separation": round(exact, 6), "orb": round(abs(exact - angle), 6),
                            "transit_longitude": display_degree(longitude), "retrograde": speed < 0,
                        })
    return sorted(result, key=lambda item: (item["exact_at"], item["first"], item["second"], item["angle"]))


def add_active_windows(instant, jd, zodiac, definitions, moving, natal, aspects, limit):
    start, end = jd - 1, jd + 1
    moving_longitude = {item["id"]: item["longitude"] for item in moving}
    natal_longitude = {item["id"]: item["longitude"] for item in natal}
    active_bodies = {item["first"] for item in aspects}
    tracks = {key: name for key, name in definitions.items() if key.lower() in active_bodies}

    def stamp(moment):
        return (instant + timedelta(days=moment - jd)).isoformat(timespec="seconds")

    for key, _, read, points in transit_tracks(start, end, zodiac, tracks):
        for item in aspects:
            if item["first"] != key.lower():
                continue
            first, base = moving_longitude[item["first"]], natal_longitude[item["second"]]
            target = min((base + offset for offset in aspect_offsets(item["angle"])),
                         key=lambda value: abs(signed_delta(first, value)))
            window = next(((a, b) for a, b in active_windows(read, target, points, limit) if a <= jd <= b), None)
            if window:
                a, b = window
                item["window"] = {
                    "start": stamp(a) if a > start else None, "end": stamp(b) if b < end else None,
                    "checked_from": stamp(start), "checked_until": stamp(end),
                }
            item.update(transit_longitude=display_degree(first), natal_longitude=display_degree(base))


def build_transit(payload: TransitInput, natal: dict | None, natal_version: str | None = None) -> dict:
    local = payload.moment()
    instant = local.astimezone(UTC)
    jd = julian_day(instant)
    if natal is not None and (natal.get("mode") == "date" or any(
        body.get("longitude") is None for body in natal["planets"]
    )):
        raise ApiError(422, "timed_natal_required", "请先用明确的出生时刻排本命盘，再查看精确行运。")
    zodiac = natal["zodiac"] if natal else payload.zodiac
    extras = natal is not None and len(natal["planets"]) > 10
    node_type = (natal.get("node_type") or "true") if natal else "true"
    moving = compute_positions(jd, zodiac, extras, node_type)
    active, forthcoming = [], []
    if natal is not None:
        def positions(offset: float):
            return {item["id"]: item["longitude"] for item in compute_positions(jd + offset, zodiac, extras, node_type)}

        active = active_aspects(moving, natal["planets"], payload.orb, positions(-1 / 240), positions(1 / 240))
        definitions = body_definitions(extras, node_type)
        add_active_windows(instant, jd, zodiac, definitions, moving, natal["planets"], active, payload.orb)
        if payload.days:
            forthcoming = upcoming_aspects(instant, payload.days, zodiac, definitions, natal["planets"])
    end = instant + timedelta(days=payload.days)
    return {
        "natal_id": str(payload.natal_id) if payload.natal_id else None, "natal": natal,
        "natal_version": natal_version, "ephemeris_version": VERSION, "natal_engine": NATAL_VERSION,
        "utc": instant.isoformat(), "local": local.isoformat(), "timezone": payload.timezone,
        "zodiac": zodiac, "orb": payload.orb, "window_end": end.astimezone(local.tzinfo).isoformat(), "days": payload.days,
        "moving": [{**item, "longitude": display_degree(item["longitude"]), "speed": round(item["speed"], 6)}
                   for item in moving],
        "active": active, "upcoming": forthcoming,
    }
