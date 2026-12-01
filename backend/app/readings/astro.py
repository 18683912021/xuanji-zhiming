from datetime import UTC, date, datetime, time
from itertools import combinations
from math import cos, isfinite, radians, sin, sqrt
from typing import Annotated, Literal
from uuid import UUID

import ephemera as eph
from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.core.errors import ApiError
from app.readings.astro_places import PlaceSource, validate_place
from app.readings.bazi import (
    BirthInput,
    birth_day_bounds,
    local_birth,
    minute_end,
    solar_date,
    validate_zone,
)
from app.readings.rules import signs

VERSION = "ephemera-0.4.1-v2"
NATAL_VERSION = "ephemera-0.4.1-natal-v3"
HOUSES = {
    "placidus": eph.HouseSystem.PLACIDUS,
    "equal": eph.HouseSystem.EQUAL,
    "whole_sign": eph.HouseSystem.WHOLE_SIGN,
}
PLANETS = {
    "SUN": "太阳",
    "MOON": "月亮",
    "MERCURY": "水星",
    "VENUS": "金星",
    "MARS": "火星",
    "JUPITER": "木星",
    "SATURN": "土星",
    "URANUS": "天王星",
    "NEPTUNE": "海王星",
    "PLUTO": "冥王星",
}
ASPECTS = ((0, "合相"), (60, "六合"), (90, "刑相"), (120, "拱相"), (180, "对冲"))
SIGN_IDS = tuple(signs)
MOON_PHASES = ("新月", "蛾眉月", "上弦月", "盈凸月", "满月", "亏凸月", "下弦月", "残月")


class AstroInput(BaseModel):
    birth: BirthInput
    time_precision: Literal["minute", "second"] | None = None
    latitude: Annotated[float, Field(gt=-90, lt=90, allow_inf_nan=False)] | None = None
    longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)] | None = None
    house_system: Literal["placidus", "equal", "whole_sign"] = "placidus"
    zodiac: Literal["tropical", "sidereal"] = "tropical"
    orb: Annotated[float, Field(ge=1, le=10)] = 6
    extras: bool = False

    node_type: Literal["true", "mean"] = "true"
    place: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    profile_id: UUID | None = None
    place_source: PlaceSource | None = None
    planets_only: bool = False

    @model_validator(mode="after")
    def validate_configuration(self) -> "AstroInput":
        validate_place(self.place_source, self.latitude, self.longitude, self.birth.timezone)
        if self.birth.birth_time is not None and not self.planets_only and (
            self.latitude is None or self.longitude is None
        ):
            raise ValueError("计算上升与宫位需要出生地经纬度。")
        if self.time_precision == "minute" and self.birth.birth_time and (
            self.birth.birth_time.second or self.birth.birth_time.microsecond
        ):
            raise ValueError("分钟精度的出生时刻不应包含秒。")
        return self


class SunSignInput(BaseModel):
    birth: BirthInput
    time_precision: Literal["minute", "second"] = "minute"

    @model_validator(mode="after")
    def check_clock(self):
        if self.birth.calendar != "solar":
            raise ValueError("太阳星座查询请使用公历日期。")
        if self.time_precision == "minute" and self.birth.birth_time and self.birth.birth_time.second:
            raise ValueError("分钟精度的出生时刻不应包含秒。")
        return self


def normalized(value: float) -> float:
    return value % 360


def display_degree(value: float) -> float:
    return normalized(round(value, 6))


def julian_day(clock: datetime) -> float:
    utc = clock.astimezone(UTC)
    fraction = (utc.hour * 3600 + utc.minute * 60 + utc.second + utc.microsecond / 1e6) / 86400
    return eph.julian_date(utc.year, utc.month, utc.day + fraction)


def lunar_geometry(clock: datetime) -> tuple[float, float]:
    jd = julian_day(clock)
    sun = eph.position(eph.Body.SUN, jd)
    moon = eph.position(eph.Body.MOON, jd)
    if sun is None or moon is None:
        raise ApiError(422, "ephemeris_data_unavailable", "星历缺少此日期的日月数据。")
    elongation = normalized(moon.longitude - sun.longitude)
    sun_lat, moon_lat = radians(sun.latitude), radians(moon.latitude)
    cosine = sin(sun_lat) * sin(moon_lat) + cos(sun_lat) * cos(moon_lat) * cos(radians(elongation))
    sun_moon = sqrt(sun.distance**2 + moon.distance**2 - 2 * sun.distance * moon.distance * cosine)
    illuminated = (1 + (moon.distance - sun.distance * cosine) / sun_moon) / 2
    return elongation, min(1, max(0, illuminated))


def moon_phase(day: date, timezone: str) -> dict:
    sample = datetime.combine(day, time(12), validate_zone(timezone))
    elongation, illuminated = lunar_geometry(sample)
    return {
        "name": MOON_PHASES[int((elongation + 22.5) // 45) % 8],
        "elongation": display_degree(elongation),
        "illumination": round(illuminated, 4),
        "sample": sample.isoformat(),
        "timezone": timezone,
        "basis": "local_noon",
    }


def build_sun_sign(payload: SunSignInput) -> dict:
    birth = payload.birth
    zone = validate_zone(birth.timezone)
    day = solar_date(birth)
    if birth.birth_time is None:
        start, end = birth_day_bounds(day, zone)
        precision = "day"
    else:
        start = local_birth(birth, day, birth.birth_time, zone)
        precision = payload.time_precision
        end = minute_end(start) if precision == "minute" else start

    def position(clock: datetime) -> tuple[str, float]:
        body = eph.position(eph.Body.SUN, julian_day(clock))
        if body is None or not isfinite(body.longitude):
            raise ApiError(422, "ephemeris_data_unavailable", "星历缺少此时段的太阳数据。")
        longitude = normalized(body.longitude)
        return SIGN_IDS[int(longitude // 30)], longitude

    first, longitude_start = position(start)
    last, longitude_end = position(end) if end != start else (first, longitude_start)
    return {
        "signs": list(dict.fromkeys((first, last))),
        "longitude_start": longitude_start,
        "longitude_end": longitude_end,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "timezone": birth.timezone,
        "time_precision": precision,
        "zodiac": "tropical",
        "ephemeris_version": VERSION,
    }


def house_for(degree: float, cusps: list[float]) -> int:
    for index, start in enumerate(cusps):
        end = cusps[(index + 1) % len(cusps)]
        if normalized(degree - start) < normalized(end - start):
            return index + 1
    raise ApiError(422, "invalid_house_geometry", "无法确定此地点的宫位。")


def signed_delta(first: float, second: float) -> float:
    return (first - second + 180) % 360 - 180


def aspect_between(first: float, second: float) -> tuple[float, int, str, float]:
    separation = abs(signed_delta(first, second))
    exact, label = min(ASPECTS, key=lambda item: abs(separation - item[0]))
    return separation, exact, label, abs(separation - exact)


def zodiac_frame(jd: float, sidereal: bool) -> tuple[float, float]:
    if not sidereal:
        return 0, 0
    offset = eph.ayanamsa_lahiri(eph.ut_to_tt(jd))
    change = signed_delta(eph.ayanamsa_lahiri(eph.ut_to_tt(jd + 0.5)),
                          eph.ayanamsa_lahiri(eph.ut_to_tt(jd - 0.5)))
    return offset, change


def body_definitions(extras: bool, node_type: str) -> dict[str, str]:
    if not extras:
        return PLANETS
    return PLANETS | {"CHIRON": "凯龙星", ("MEAN_NODE" if node_type == "mean" else "TRUE_NODE"): "北交点"}


def planetary_position(name: str, jd: float, offset: float, frame_speed: float) -> tuple[float, float]:
    position = eph.position(getattr(eph.Body, name), jd)
    if position is None or not all(isfinite(item) for item in (position.longitude, position.longitude_speed)):
        raise ApiError(422, "ephemeris_data_unavailable", "星历缺少此星体的数据。")
    return normalized(position.longitude - offset), position.longitude_speed - frame_speed


def compute_positions(jd: float, zodiac: str, extras: bool, node_type: str) -> list[dict]:
    offset, frame_speed = zodiac_frame(jd, zodiac == "sidereal")
    return [
        {"id": key.lower(), "name": name, "longitude": longitude, "speed": speed,
         "sign": SIGN_IDS[int(longitude // 30)], "retrograde": speed < 0}
        for key, name in body_definitions(extras, node_type).items()
        for longitude, speed in (planetary_position(key, jd, offset, frame_speed),)
    ]


def observed_range(key: str, frames: list[tuple[float, float, float]], sidereal: bool) -> dict:
    def read(jd: float) -> tuple[float, float]:
        return planetary_position(key, jd, *zodiac_frame(jd, sidereal))

    samples = [planetary_position(key, *frame) for frame in frames]
    degrees = [value[0] for value in samples]
    speeds = [value[1] for value in samples]
    for index in range(len(frames) - 1):
        if speeds[index] * speeds[index + 1] >= 0:
            continue
        low, high = frames[index][0], frames[index + 1][0]
        for _ in range(28):
            middle = (low + high) / 2
            if read(middle)[1] * speeds[index] > 0:
                low = middle
            else:
                high = middle
        degrees.append(read((low + high) / 2)[0])
    first = degrees[0]
    offsets = [signed_delta(degree, first) for degree in degrees]
    minimum, maximum = first + min(offsets), first + max(offsets)
    return {
        "from": display_degree(minimum), "to": display_degree(maximum),
        "wraps_zero": minimum < 0 or maximum >= 360,
        "signs": [SIGN_IDS[index % 12] for index in range(int(minimum // 30), int(maximum // 30) + 1)],
        "motion": "variable" if min(speeds) < 0 < max(speeds) else ("retrograde" if max(speeds) < 0 else "direct"),
    }


def date_chart(payload: AstroInput, day: date) -> dict:
    local_start, local_end = birth_day_bounds(day, validate_zone(payload.birth.timezone))
    start, end = julian_day(local_start), julian_day(local_end)
    intervals = max(1, int((end - start) * 24) + 1)
    sidereal = payload.zodiac == "sidereal"
    times = [start + (end - start) * i / intervals for i in range(intervals + 1)]
    frames = [(instant, *zodiac_frame(instant, sidereal)) for instant in times]
    planets = []
    for key, name in body_definitions(payload.extras, payload.node_type).items():
        span = observed_range(key, frames, sidereal)
        planets.append({"id": key.lower(), "name": name, "longitude": None, "house": None,
                        "sign": span["signs"][0] if len(span["signs"]) == 1 else None,
                        "retrograde": None, "range": span})
    return {
        "mode": "date", "time_precision": "day", "house_system": None, "planets": planets,
        "ascendant": None, "midheaven": None, "cusps": [], "aspects": [], "utc": None,
        "utc_start": local_start.astimezone(UTC).isoformat(), "utc_end": local_end.astimezone(UTC).isoformat(),
    }


def chart_settings(payload: AstroInput, day: date, timezone: str) -> dict:
    return {
        "zodiac": payload.zodiac, "ayanamsa": "lahiri" if payload.zodiac == "sidereal" else None,
        "orb": payload.orb, "timezone": timezone, "local_date": day.isoformat(),
        "node_type": payload.node_type if payload.extras else None, "latitude": payload.latitude,
        "longitude": payload.longitude, "place": payload.place, "ephemeris_version": NATAL_VERSION,
        "frame": "geocentric_ecliptic_of_date",
        **({"place_source": payload.place_source.model_dump()} if payload.place_source else {}),
    }


def build_astro(payload: AstroInput) -> dict:
    birth = payload.birth
    day = solar_date(birth)
    if birth.birth_time is None:
        return {**chart_settings(payload, day, birth.timezone), **date_chart(payload, day)}
    clock = local_birth(birth, day, birth.birth_time, validate_zone(birth.timezone))
    if payload.planets_only:
        return {
            **chart_settings(payload, day, birth.timezone), "mode": "timed",
            "house_system": None, "time_precision": payload.time_precision or "unspecified",
            "local_time": clock.isoformat(), "utc": clock.astimezone(UTC).isoformat(),
            **chart_geometry(compute_positions(julian_day(clock), payload.zodiac, payload.extras,
                                               payload.node_type), [], None, None, payload.orb),
        }
    return timed_astro(payload, clock)


def natal_example_input() -> AstroInput:
    return AstroInput(
        birth=BirthInput(year=2000, month=1, day=1, birth_time=time(12), timezone="Europe/London"),
        latitude=51.5074, longitude=-0.1278, place="伦敦", time_precision="minute",
    )


def timed_astro(
    payload: AstroInput, clock: datetime, *, timezone: str | None = None, precision: str | None = None
) -> dict:
    assert payload.latitude is not None and payload.longitude is not None
    timezone = timezone or payload.birth.timezone
    utc = clock.astimezone(UTC)
    local = utc.astimezone(validate_zone(timezone))
    jd = julian_day(utc)
    asc, mc = eph.asc_mc(jd, payload.longitude, payload.latitude)
    if not all(isfinite(value) for value in (asc, mc)):
        raise ApiError(422, "invalid_house_geometry", "该地点无法计算有效的上升点与天顶。")
    offset, _ = zodiac_frame(jd, payload.zodiac == "sidereal")
    if payload.house_system == "whole_sign":
        first = int(normalized(asc - offset) // 30) * 30
        cusps = [normalized(first + index * 30) for index in range(12)]
    else:
        geometry = eph.houses_info(jd, payload.longitude, payload.latitude, HOUSES[payload.house_system])
        if geometry is not None and geometry.fallback:
            raise ApiError(422, "high_latitude_house_system", "高纬度地点请选择等宫制或整宫制。")
        if (geometry is None or len(geometry.cusps) != 12 or
                not all(isfinite(value) for value in geometry.cusps)):
            raise ApiError(422, "invalid_house_geometry", "该地点无法计算所选宫制。")
        cusps = [normalized(item - offset) for item in geometry.cusps]

    return {
        **chart_settings(payload, local.date(), timezone), "mode": "timed",
        "house_system": payload.house_system,
        "time_precision": precision or payload.time_precision or "unspecified",
        "local_time": local.isoformat(), "utc": utc.isoformat(),
        **chart_geometry(
            compute_positions(jd, payload.zodiac, payload.extras, payload.node_type),
            cusps, normalized(asc - offset), normalized(mc - offset), payload.orb,
        ),
    }


def chart_geometry(
    positions: list[dict], cusps: list[float], ascendant: float | None, midheaven: float | None,
    orb: float,
) -> dict:
    aspects = []
    for first, second in combinations(positions, 2):
        separation, exact, label, margin = aspect_between(first["longitude"], second["longitude"])
        if margin <= orb:
            aspects.append(
                {"first": first["id"], "second": second["id"], "name": label,
                 "angle": exact, "separation": round(separation, 6), "orb": round(margin, 6)}
            )
    return {
        "ascendant": display_degree(ascendant) if ascendant is not None else None,
        "midheaven": display_degree(midheaven) if midheaven is not None else None,
        "cusps": [display_degree(item) for item in cusps],
        "planets": [
            {**item, "longitude": display_degree(item["longitude"]),
             "speed": round(item["speed"], 6) if item.get("speed") is not None else None,
             "house": house_for(item["longitude"], cusps) if cusps else None}
            for item in positions
        ],
        "aspects": aspects,
    }
