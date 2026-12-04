from datetime import UTC
from math import ceil, floor
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.accounts.models import BirthProfile
from app.core.errors import ApiError
from app.readings.astro import (
    ASPECTS,
    NATAL_VERSION,
    AstroInput,
    build_astro,
    compute_positions,
    display_degree,
    house_for,
    julian_day,
    normalized,
    signed_delta,
)
from app.readings.astro_places import PlaceSource, birth_precision, validate_place
from app.readings.bazi import BirthInput, local_birth, solar_date, validate_zone

VERSION = "western-synastry-1"
TOPICS = {
    "relationship": {
        "label": "爱情与沟通", "priority": ("moon", "venus", "mercury"),
        "prompt": "各自说出一种能感到被理解的回应，再选一个在下次对话中可以尝试的做法。",
    },
    "peers": {
        "label": "朋友与同事", "priority": ("mercury", "mars", "jupiter"),
        "prompt": "各自说一件希望对方主动沟通的事，再约定谁负责发起和确认。",
    },
    "routine": {
        "label": "生活节奏", "priority": ("moon", "saturn", "mars"),
        "prompt": "分别写下一项需要稳定的安排和一项可以弹性处理的安排，选一处交换意见。",
    },
}


class SynastryMember(BaseModel):
    profile_id: UUID
    natal_snapshot_id: UUID | None = None
    latitude: Annotated[float, Field(gt=-90, lt=90, allow_inf_nan=False)] | None = None
    longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)] | None = None
    place: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""

    birth: BirthInput | None = None
    time_precision: Literal["minute", "second"] | None = None
    place_source: PlaceSource | None = None

    @model_validator(mode="after")
    def validate_location(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("请同时填写出生地经度和纬度，或留空只比较星体。")
        return self


class SynastryInput(BaseModel):
    first: SynastryMember
    second: SynastryMember
    zodiac: Literal["tropical", "sidereal"] = "tropical"
    house_system: Literal["placidus", "equal", "whole_sign"] = "placidus"
    orb: Annotated[float, Field(ge=1, le=10, allow_inf_nan=False)] = 6
    extras: bool = False
    node_type: Literal["true", "mean"] = "true"
    topic: Literal["relationship", "peers", "routine"] = "relationship"

    @model_validator(mode="after")
    def distinct_members(self):
        if self.first.profile_id == self.second.profile_id:
            raise ValueError("请选择两份不同的出生档案。")
        return self


def build_member(slot: str, member: SynastryMember, profile: BirthProfile, options: SynastryInput) -> dict:
    birth = member.birth or BirthInput.from_saved(profile.birth)
    precision = birth_precision(birth, member.time_precision if member.birth else profile.details.get("time_precision"))
    if not member.natal_snapshot_id:
        try:
            validate_place(member.place_source, member.latitude, member.longitude, birth.timezone)
        except ValueError as error:
            raise ApiError(422, "invalid_chart_place", str(error)) from error
    location = (
        {"latitude": member.latitude, "longitude": member.longitude, "place": member.place or profile.details.get("city", ""),
         **({"place_source": member.place_source} if member.place_source else {})}
        if member.latitude is not None else None
    )
    common = {key: getattr(options, key) for key in ("zodiac", "house_system", "orb", "extras", "node_type")}
    missing_houses = None
    chart = None
    if birth.birth_time is None or location is not None:
        try:
            coordinates = {key: value for key, value in (location or {}).items() if key != "place_source"}
            chart = build_astro(AstroInput(birth=birth, time_precision=precision, **common, **coordinates))
            if member.place_source:
                chart["place_source"] = member.place_source.model_dump()
        except ApiError as error:
            if error.code not in ("high_latitude_house_system", "invalid_house_geometry"):
                raise
            missing_houses = error.message
    if chart is None:
        assert birth.birth_time is not None
        clock = local_birth(birth, solar_date(birth), birth.birth_time, validate_zone(birth.timezone))
        planets = compute_positions(julian_day(clock), options.zodiac, options.extras, options.node_type)
        chart = {
            "mode": "timed", "time_precision": precision, "timezone": birth.timezone,
            "local_time": clock.isoformat(), "utc": clock.astimezone(UTC).isoformat(),
            "ephemeris_version": NATAL_VERSION, "house_system": None, "cusps": [],
            "ascendant": None, "midheaven": None,
            "planets": [
                {**planet, "longitude": display_degree(planet["longitude"]), "speed": round(planet["speed"], 6), "house": None}
                for planet in planets
            ],
        }
        if not missing_houses:
            missing_houses = "补齐出生地经纬度后可计算本人的宫位。"
    if birth.birth_time is None:
        missing_houses = "出生时间不详，已按所选时区的出生日期计算星体范围。"
    return {
        "slot": slot, "id": str(profile.id), "name": profile.name, "birth": birth.model_dump(mode="json"),
        **({"natal_snapshot_id": str(member.natal_snapshot_id)} if member.natal_snapshot_id else {}),
        "location": ({
            **location,
            **({"place_source": member.place_source.model_dump()} if member.place_source else {}),
        } if location else None), "chart": chart, "missing_houses": missing_houses,
    }


def longitude_interval(planet: dict) -> tuple[float, float]:
    if planet["longitude"] is not None:
        value = planet["longitude"]
        return value, value
    start, end = planet["range"]["from"], planet["range"]["to"]
    return start, start + normalized(end - start)


def separation_range(first: tuple[float, float], second: tuple[float, float]) -> tuple[float, float]:
    start, end = first[0] - second[1], first[1] - second[0]
    # The shortest-angle function turns only at multiples of 180 degrees.
    values = [abs(signed_delta(value, 0)) for value in (start, end)]
    values.extend(float(180 * (step % 2)) for step in range(ceil(start / 180), floor(end / 180) + 1))
    return min(values), max(values)


def compare_planets(a: dict, b: dict, orb: float) -> tuple[list[dict], int]:
    aspects = []
    uncertain = 0
    for first in a["chart"]["planets"]:
        for second in b["chart"]["planets"]:
            low, high = separation_range(longitude_interval(first), longitude_interval(second))
            boundary_crossed = False
            for angle, name in ASPECTS:
                margin = max(abs(low - angle), abs(high - angle))
                if margin <= orb + 1e-9:
                    aspects.append({
                        "id": f"{first['id']}:{second['id']}:{angle}",
                        "first": first["id"], "second": second["id"], "name": name, "angle": angle,
                        "separation": [round(low, 6), round(high, 6)], "max_deviation": round(margin, 6),
                    })
                    break
                if low <= angle + orb and high >= angle - orb:
                    boundary_crossed = True
            else:
                uncertain += int(boundary_crossed)
    return aspects, uncertain


def overlays(sender: dict, receiver: dict) -> list[dict]:
    cusps = receiver["chart"]["cusps"]
    if not cusps:
        return []
    result = []
    for planet in sender["chart"]["planets"]:
        start, end = longitude_interval(planet)
        house = house_for(normalized(start), cusps)
        cusp, following = cusps[house - 1], cusps[house % 12]
        width = normalized(following - cusp)
        if normalized(start - cusp) + end - start >= width:
            continue
        result.append({
            "planet": planet["id"], "house": house, "cusps": [cusp, following],
            "longitude": [display_degree(start), display_degree(end)], "from": sender["slot"], "to": receiver["slot"],
        })
    return result


def build_synastry(first_profile: BirthProfile, second_profile: BirthProfile, opts: SynastryInput) -> dict:
    a = build_member("A", opts.first, first_profile, opts)
    b = build_member("B", opts.second, second_profile, opts)
    aspects, uncertain = compare_planets(a, b, opts.orb)
    topic = TOPICS[opts.topic]
    priority = topic["priority"]
    aspects.sort(key=lambda item: (
        -sum(body in priority for body in (item["first"], item["second"])), item["max_deviation"],
        sorted((item["first"], item["second"])), item["angle"],
    ))
    return {
        "version": VERSION, "natal_version": NATAL_VERSION, "members": [a, b], "aspects": aspects,
        "overlays": overlays(a, b) + overlays(b, a), "uncertain_pairs": uncertain,
        "settings": {key: getattr(opts, key) for key in ("zodiac", "house_system", "orb", "extras", "node_type")},
        "topic": {"id": opts.topic, "label": topic["label"], "prompt": topic["prompt"]},
    }
