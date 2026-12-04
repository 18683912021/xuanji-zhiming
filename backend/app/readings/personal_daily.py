import hashlib
import json
from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.core.db import utc_now
from app.readings.fortune import daily_culture
from app.readings.fortune_index import INDEX_VERSION, reference_index
from app.core.beijing_time import BEIJING_TIME_ZONE

from app.core.errors import ApiError
from app.readings.astro import (
    ASPECTS,
    NATAL_VERSION,
    AstroInput,
    body_definitions,
    build_astro,
    display_degree,
    julian_day,
    natal_example_input,
    signed_delta,
)
from app.readings.astro_places import PlaceSource, birth_precision
from app.readings.astro_transit import (
    EXACT_DEGREES,
    active_windows,
    aspect_offsets,
    crossing_times,
    transit_tracks,
)
from app.readings.bazi import BirthInput, local_candidates, validate_zone
from app.readings.personal_daily_editorial import EDITORIAL_VERSION, interpret
from app.readings.rules import signs

VERSION = "personal-daily-v1"
ORB = 3.0
EVENT_LIMIT = 3
EPOCH = datetime(2000, 1, 1, 12, tzinfo=UTC)
EPOCH_JD = julian_day(EPOCH)


class PersonalDayInput(BaseModel):
    day: date
    timezone: Annotated[str, Field(max_length=64)] = BEIJING_TIME_ZONE
    event: Annotated[str, Field(max_length=90)] | None = None

    @model_validator(mode="after")
    def validate_day(self):
        validate_zone(self.timezone)
        if not 1901 <= self.day.year <= 2099:
            raise ValueError("个人每日查询范围为 1901 至 2099 年。")
        return self


class PersonalDayEventInput(PersonalDayInput):
    profile_id: UUID
    selected_event: Annotated[str, Field(min_length=1, max_length=90)] | None = None
    source_revision: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def daily_source_revision(name: str, birth: dict, details: dict) -> str:
    data = (VERSION, NATAL_VERSION, EDITORIAL_VERSION, INDEX_VERSION, name, birth, details)
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def daily_overview(day: dict) -> dict:
    facts = day["facts"]
    bodies = {body["id"]: signs.get(body.get("sign"), {}).get("name")
              for body in facts["natal"]["planets"] if body["id"] in ("sun", "moon")}
    return {"theme": day["editorial"]["theme"], "action": day["editorial"]["focus"],
            "natal_signs": {key: label for key, label in (("太阳", bodies.get("sun")), ("月亮", bodies.get("moon"))) if label},
            "missing": [{"time": "出生时刻", "location": "出生地"}[key] for key in facts["missing"]],
            "has_houses": facts["natal"]["ascendant"] is not None,
            "aspects": [{key: event[key] for key in ("transit_name", "natal_name", "name", "phase", "observed_local")}
                        for event in facts["events"]]}


def daily_event_snapshot(day: dict, event_id: str | None, name: str) -> dict:
    event = next((event for event in day["facts"]["events"] if event["id"] == event_id), None)
    if event_id is not None and event is None:
        raise ApiError(404, "daily_event_not_found", "这个相位不在所选日期的结果中，请重新查看。")
    return {
        **{field: day[field] for field in (
            "day", "timezone", "day_start", "day_end", "orb_limit", "rules_version", "ephemeris_version",
        )},
        "name": name,
        "event": event, "overview": daily_overview(day), "index": day.get("index"), "cultural": day.get("cultural"),
    }

def day_bounds(day: date, timezone: str) -> tuple[datetime, datetime]:
    zone = validate_zone(timezone)

    def day_start(local_day: date) -> datetime:
        midnight = datetime.combine(local_day, time.min)
        candidates = local_candidates(midnight, zone)
        if candidates:
            return candidates[0].astimezone(UTC)
        # A gap can start at midnight and historical IANA offsets include seconds.
        earlier, later = sorted(midnight.replace(tzinfo=zone, fold=fold).astimezone(UTC)
                                for fold in (0, 1))
        while (later - earlier).total_seconds() > 1:
            middle = earlier + timedelta(seconds=int((later - earlier).total_seconds()) // 2)
            if middle.astimezone(zone).date() < local_day:
                earlier = middle
            else:
                later = middle
        return later

    start = day_start(day)
    if start.astimezone(zone).date() != day:
        raise ApiError(422, "skipped_analysis_date", "所选分析时区跳过了这一天，请改选日期。")
    return start, day_start(day + timedelta(days=1))


def stamp(moment: float, zone=UTC) -> str:
    seconds = round((moment - EPOCH_JD) * 86400)
    return (EPOCH + timedelta(seconds=seconds)).astimezone(zone).isoformat()


def requested_event(event: str | None) -> tuple[str, str, str, datetime] | None:
    if not event:
        return None
    try:
        first, second, angle, utc = event.split("~")
        instant = datetime.fromisoformat(utc)
        return (first, second, angle, instant.astimezone(UTC)) if instant.tzinfo is not None else None
    except ValueError:
        return None


def daily_events(
    start: datetime, end: datetime, zone, natal: dict, event: str | None = None, *,
    focus_only: bool = False, limit: int | None = EVENT_LIMIT,
) -> tuple[list[dict], int]:
    day_start, day_end = julian_day(start), julian_day(end)
    # The small padding distinguishes a boundary at midnight from a clipped interval.
    search_start, search_end = day_start - 1 / 1440, day_end + 1 / 1440
    found = []
    focus = requested_event(event)
    if focus_only and focus is None:
        return [], 0
    extras = len(natal["planets"]) > 10
    definitions = body_definitions(extras, natal.get("node_type") or "true")
    if focus_only and focus:
        definitions = {key: value for key, value in definitions.items() if key.lower() == focus[0]}
    for key, moving_name, read, points in transit_tracks(
        search_start, search_end, natal["zodiac"], definitions
    ):
        for base in natal["planets"]:
            for angle, label in ASPECTS:
                if focus_only and focus and (base["id"], str(angle)) != focus[1:3]:
                    continue
                for offset in aspect_offsets(angle):
                    target = base["longitude"] + offset
                    exacts = list(crossing_times(read, target, points))
                    for entered, exited in active_windows(read, target, points, ORB):
                        first, last = max(entered, day_start), min(exited, day_end)
                        if last <= first:
                            continue
                        exact = [point for point in exacts if first <= point <= last and point < day_end]
                        focused = next((
                            point for point in exact
                            if focus and focus[:3] == (key.lower(), base["id"], str(angle))
                            and abs((point - EPOCH_JD) * 86400 + EPOCH.timestamp() - focus[3].timestamp()) < 0.1
                        ), None)
                        if focus_only and focused is None:
                            continue
                        sample = focused if focused is not None else exact[0] if exact else (first + last) / 2

                        def evidence_stamp(point, tz=UTC):
                            if focus and point == focused:
                                return focus[3].astimezone(tz).isoformat(timespec="milliseconds")
                            return stamp(point, tz)
                        moving_degree, speed = read(sample)
                        separation = abs(signed_delta(moving_degree, base["longitude"]))
                        margin = abs(separation - angle)
                        direction = signed_delta(moving_degree, target) * speed
                        phase = ("exact" if margin <= EXACT_DEGREES else
                                 "stationary" if abs(speed) < 1e-7 else
                                 "applying" if direction < 0 else "separating")
                        started = entered if day_start <= entered < day_end else None
                        ended = exited if day_start <= exited < day_end else None
                        marks = [(point, "exact") for point in exact]
                        marks.append((started if started is not None else first,
                                      "start" if started is not None else "ongoing"))
                        if ended is not None:
                            marks.append((ended, "ended"))
                        facts = {
                            "id": f"{key.lower()}:{base['id']}:{angle}:{offset}:{stamp(first)}",
                            "first": key.lower(), "second": base["id"],
                            "transit_name": moving_name, "natal_name": base["name"],
                            "angle": angle, "name": label, "phase": phase,
                            "separation": round(separation, 6), "orb": round(margin, 6),
                            "transit_longitude": display_degree(moving_degree),
                            "natal_longitude": base["longitude"],
                            "observed_at": evidence_stamp(sample), "observed_local": evidence_stamp(sample, zone),
                            "marks": [
                                {"kind": kind, "utc": evidence_stamp(point), "local": evidence_stamp(point, zone)}
                                for point, kind in sorted(marks, key=lambda item: item[0])
                            ],
                        }
                        order = (0, exact[0], margin) if exact else (1, margin, first)
                        found.append(((focused is None, *order, angle, facts["id"]), facts))
    found.sort(key=lambda item: item[0])
    return [facts for _, facts in found[:limit]], len(found)


@lru_cache(maxsize=128)
def build_personal_daily(day: date, timezone: str, natal_input: str, location_basis: str | None, event: str | None = None) -> dict:
    start, end = day_bounds(day, timezone)
    config = AstroInput.model_validate_json(natal_input)
    natal = build_astro(config)
    timed = natal["mode"] == "timed"
    all_events, total = daily_events(start, end, validate_zone(timezone), natal, event, limit=None) if timed else ([], 0)
    events = all_events[:EVENT_LIMIT]
    index = reference_index(all_events, natal, start=start.isoformat(), end=end.isoformat(),
                            source="当天五种主要相位，含跨日影响", orb_limit=ORB)
    return {
        "day": day.isoformat(), "timezone": timezone, "day_start": start.isoformat(),
        "day_end": end.isoformat(), "orb_limit": ORB, "rules_version": VERSION,
        "ephemeris_version": NATAL_VERSION, "editorial_version": EDITORIAL_VERSION,
        "editorial": interpret(events, timed), "index": index,
        "facts": {"events": events, "total": total, "natal": natal,
                  "missing": [key for key, missing in (("time", not timed), ("location", location_basis is None))
                              if missing], "location_basis": location_basis},
    }


def profile_natal_input(birth: dict, details: dict) -> tuple[AstroInput, str | None]:
    try:
        natal_birth = BirthInput.from_saved(birth)
    except ValidationError as error:
        raise ApiError(422, "update_birth_profile", "请检查档案中的出生日期、时刻和时区。") from error
    latitude, longitude = details.get("latitude"), details.get("longitude")
    reference = details.get("place_source")
    located = latitude is not None and longitude is not None
    config = {
        "birth": natal_birth, "time_precision": birth_precision(natal_birth, details.get("time_precision")),
        "place": details.get("city") or "",
    }
    location_basis = None
    if located:
        try:
            source = PlaceSource.model_validate(reference) if reference else None
            natal = AstroInput(**config, latitude=latitude, longitude=longitude, place_source=source)
            location_basis = source.source if source else "coordinates"
        except ValidationError:
            located = False
    if not located:
        natal = AstroInput(**config, planets_only=True)
    return natal, location_basis


def with_culture(result: dict) -> dict:
    sun = next((body for body in result["facts"]["natal"]["planets"] if body["id"] == "sun"), None)
    return {**result, "cultural": daily_culture(sun.get("sign") if sun else None,
                                               date.fromisoformat(result["day"]), utc_now())}


def profile_day(payload: PersonalDayInput, birth: dict, details: dict) -> dict:
    natal, location_basis = profile_natal_input(birth, details)
    try:
        result = build_personal_daily(payload.day, payload.timezone, natal.model_dump_json(), location_basis, payload.event)
    except ApiError as error:
        if error.code not in ("high_latitude_house_system", "invalid_house_geometry"):
            raise
        natal = natal.model_copy(update={"planets_only": True, "latitude": None, "longitude": None, "place_source": None})
        result = build_personal_daily(payload.day, payload.timezone, natal.model_dump_json(), location_basis, payload.event)
    return {**with_culture(result), "sample": False}


def example_day(payload: PersonalDayInput) -> dict:
    config = natal_example_input()
    return {**with_culture(build_personal_daily(payload.day, payload.timezone, config.model_dump_json(), "example", payload.event)),
            "sample": True}
