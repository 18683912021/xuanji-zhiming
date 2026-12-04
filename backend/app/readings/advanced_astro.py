from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from math import asin, atan2, cos, degrees, hypot, radians, sin
from typing import Annotated, Literal
from uuid import UUID

import ephemera as eph
from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.core.errors import ApiError
from app.readings.astro import (
    NATAL_VERSION,
    PLANETS,
    SIGN_IDS,
    AstroInput,
    build_astro,
    chart_geometry,
    compute_positions,
    display_degree,
    julian_day,
    normalized,
    planetary_position,
    signed_delta,
    timed_astro,
    zodiac_frame,
)
from app.readings.astro_places import PlaceSource, birth_precision, validate_place
from app.readings.bazi import BirthInput, birth_day_bounds, validate_zone

VERSION = "advanced-astro-v1"
YEAR_DAYS = 365.2422
MONTH_DAYS = 27.32158218
COMPUTED_PRECISION = timedelta(milliseconds=100)
SEARCH_STEP = timedelta(days=1)
CoordinateLatitude = Annotated[float, Field(gt=-90, lt=90, allow_inf_nan=False)]
CoordinateLongitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
DateOption = Annotated[date, Field(ge=date(1901, 1, 1), le=date(2099, 12, 31))]
ChartMethod = Literal[
    "composite", "solar-return", "lunar-return", "tertiary", "secondary", "solar-arc",
    "firdaria", "profection", "relocation",
]
RETURN_BODIES = {"solar-return": "SUN", "lunar-return": "MOON"}
PROGRESSIONS = {"tertiary", "secondary", "solar-arc"}
LABELS = {
    "composite": ("组合盘", "短弧中点"),
    "solar-return": ("日返盘", "本命太阳黄经的首次返回"),
    "lunar-return": ("月返盘", "本命月亮黄经的首次返回"),
    "tertiary": ("三限盘", "三限 I · 每个已满热带月映射一个星历日"),
    "secondary": ("次限盘", "次限 · 一热带年映射一星历日 · 本命宫位"),
    "solar-arc": ("日弧盘", "真太阳弧 · 正向等弧推移"),
    "firdaria": ("法达", "传统法达 · 夜盘交点置尾"),
    "profection": ("年小限", "整宫年小限 · 传统守护"),
    "relocation": ("地点重置盘", "固定出生瞬间，按新地点重算宫位"),
}
CLASSICAL = ("SUN", "VENUS", "MERCURY", "MOON", "SATURN", "JUPITER", "MARS")
FIRDARIA_YEARS = dict(zip((*CLASSICAL, "NORTH_NODE", "SOUTH_NODE"), (10, 8, 13, 9, 11, 12, 7, 3, 2)))
RULERS = ("MARS", "VENUS", "MERCURY", "MOON", "SUN", "MERCURY", "VENUS", "MARS",
          "JUPITER", "SATURN", "SATURN", "JUPITER")
BODY_LABELS = PLANETS | {"NORTH_NODE": "北交点", "SOUTH_NODE": "南交点"}


class Location(BaseModel):
    latitude: CoordinateLatitude
    longitude: CoordinateLongitude
    place: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    place_source: PlaceSource | None = None


class ChartMember(Location):
    latitude: CoordinateLatitude | None = None
    longitude: CoordinateLongitude | None = None
    profile_id: UUID
    birth: BirthInput | None = None
    time_precision: Literal["minute", "second"] | None = None


class DestinationLocation(Location):
    timezone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)]


class AdvancedInput(BaseModel):
    method: ChartMethod
    source_reading_id: UUID | None = None
    first: ChartMember
    second: ChartMember | None = None
    target_date: DateOption | None = None
    window_days: Annotated[int, Field(ge=1, le=370)] | None = None
    location: DestinationLocation | None = None
    zodiac: Literal["tropical", "sidereal"] = "tropical"
    house_system: Literal["placidus", "equal", "whole_sign"] = "placidus"
    orb: Annotated[float, Field(ge=1, le=10, allow_inf_nan=False)] = 6
    extras: bool = False
    node_type: Literal["true", "mean"] = "true"

    @model_validator(mode="after")
    def validate_method(self):
        if self.method == "composite":
            if self.second is None or self.second.profile_id == self.first.profile_id:
                raise ValueError("组合盘需要两份不同的出生档案。")
        elif self.second is not None:
            raise ValueError("这个盘型只使用一份出生档案。")
        if self.method in RETURN_BODIES or self.method == "relocation":
            if self.location is None:
                raise ValueError("请填写所选地点的经纬度及时区。")
            validate_zone(self.location.timezone)
            validate_place(self.location.place_source, self.location.latitude, self.location.longitude, self.location.timezone)
        elif self.location is not None:
            raise ValueError("这个盘型沿用出生地点。")
        if (self.method not in ("composite", "relocation")) != (self.target_date is not None):
            raise ValueError("请根据所选盘型填写目标日期。")
        if self.window_days is not None:
            if self.method not in RETURN_BODIES:
                raise ValueError("只有返回盘需要搜索天数。")
            if self.method == "lunar-return" and self.window_days > 33:
                raise ValueError("月返搜索天数为 1–33 日。")
        return self


def natal_input(member: ChartMember, profile, options: AdvancedInput) -> AstroInput:
    birth = member.birth or BirthInput.from_saved(profile.birth)
    clock = birth.birth_time
    if clock is None:
        raise ApiError(422, "advanced_requires_birth_time", "请补充出生时刻后再计算进阶盘。")
    if member.latitude is None or member.longitude is None:
        raise ApiError(422, "advanced_requires_birth_place", "请补充出生地经纬度后再计算进阶盘。")
    precision = birth_precision(birth, member.time_precision if member.birth else profile.details.get("time_precision"))
    return AstroInput(
        birth=birth, time_precision=precision,
        latitude=member.latitude, longitude=member.longitude,
        place=member.place or profile.details.get("city", ""),
        place_source=None if options.source_reading_id else member.place_source,
        **options.model_dump(include={"zodiac", "house_system", "orb", "extras", "node_type"}),
    )


def midnight_bounds(day: date, timezone: str) -> tuple[datetime, datetime]:
    try:
        start, end = birth_day_bounds(day, validate_zone(timezone))
    except ValueError as cause:
        raise ApiError(422, "advanced_skipped_date", "所选时区跳过了该日期，请另选一天。") from cause
    return start.astimezone(UTC), end.astimezone(UTC)


def circular_midpoint(first: float, second: float) -> tuple[float, bool]:
    first, second = sorted((normalized(first), normalized(second)))
    delta = signed_delta(second, first)
    if abs(abs(delta) - 180) <= 1e-9:
        return min(normalized(first - 90), normalized(first + 90)), True
    return normalized(first + delta / 2), False


def usable_cusps(cusps: list[float]) -> bool:
    widths = [normalized(cusps[(i + 1) % 12] - cusp) for i, cusp in enumerate(cusps)]
    return (min(widths) > 1e-6 and abs(sum(widths) - 360) < 1e-6
            and all(abs(abs(signed_delta(cusps[i + 6], cusps[i])) - 180) <= 2e-6 for i in range(6)))


def point_at(body: dict, longitude: float) -> dict:
    longitude = normalized(longitude)
    return {**body, "longitude": longitude, "sign": SIGN_IDS[int(longitude // 30)],
            "retrograde": None, "speed": None}


def composite(first: dict, second: dict) -> tuple[dict, dict]:
    choices: list[str] = []

    def midpoint(a: float, b: float, label: str) -> float:
        point, ambiguous = circular_midpoint(a, b)
        if ambiguous:
            choices.append(label)
        return point

    planets = [point_at(a, midpoint(a["longitude"], b["longitude"], a["name"]))
               for a, b in zip(first["planets"], second["planets"], strict=True)]
    cusps = [midpoint(a, b, f"第 {i} 宫宫头")
             for i, (a, b) in enumerate(zip(first["cusps"], second["cusps"], strict=True), 1)]
    asc = midpoint(first["ascendant"], second["ascendant"], "上升")
    mc = midpoint(first["midheaven"], second["midheaven"], "天顶")
    if not usable_cusps(cusps):
        cusps = []
    return {
        **{key: value for key, value in first.items() if key != "place_source"},
        "utc": None, "local_time": None, "local_date": None, "timezone": None,
        "latitude": None, "longitude": None, "place": "", "time_precision": "symbolic",
        "house_system": first["house_system"] if cusps else None,
        **chart_geometry(planets, cusps, asc, mc, first["orb"]),
    }, {"tie_points": choices, "houses_defined": bool(cusps)}


def location_time_midpoint(
    first: datetime, second: datetime, a: Location, b: Location
) -> tuple[datetime, float, float]:
    """Candidate uncorrected spherical Davison midpoint, kept out of the public API."""
    def vector(location: Location) -> tuple[float, float, float]:
        latitude, longitude = radians(location.latitude), radians(location.longitude)
        return cos(latitude) * cos(longitude), cos(latitude) * sin(longitude), sin(latitude)

    x, y, z = (left + right for left, right in zip(vector(a), vector(b), strict=True))
    plane = hypot(x, y)
    if hypot(plane, z) < 1e-9:
        raise ApiError(422, "antipodal_places", "两个出生点接近反足，请先指定参考地点。")
    if plane < 1e-9:
        raise ApiError(422, "polar_midpoint", "球面中点位于地极，请先指定参考地点。")
    left, right = sorted((first.astimezone(UTC), second.astimezone(UTC)))
    return left + (right - left) / 2, degrees(atan2(z, plane)), degrees(atan2(y, x))


def first_return(
    start: datetime, end: datetime, natal_degree: float, longitude: Callable[[datetime], float]
) -> datetime:
    left = start
    residual = signed_delta(longitude(left), natal_degree) if left < end else 1.0
    while left < end:
        if abs(residual) < 1e-9:
            return left
        right = min(left + SEARCH_STEP, end)
        later = signed_delta(longitude(right), natal_degree)
        if residual < 0 < later and later - residual < 180:
            while right - left > COMPUTED_PRECISION:
                middle = left + (right - left) / 2
                if signed_delta(longitude(middle), natal_degree) < 0:
                    left = middle
                else:
                    right = middle
            return left + (right - left) / 2
        left, residual = right, later
    raise ApiError(422, "return_outside_window", "所选日期范围内没有找到返回时刻，可调整起始日期或搜索天数。")


def with_location(base: AstroInput, location: DestinationLocation) -> AstroInput:
    return base.model_copy(update={
        "place": location.place, "latitude": location.latitude, "longitude": location.longitude,
        "place_source": location.place_source,
    })


def return_chart(options: AdvancedInput, base: AstroInput, native: datetime) -> tuple[dict, dict]:
    assert options.location is not None and options.target_date is not None
    method = options.method
    body = RETURN_BODIES[method]
    days = options.window_days or (370 if body == "SUN" else 30)
    timezone = options.location.timezone
    start = midnight_bounds(options.target_date, timezone)[0]
    end = midnight_bounds(options.target_date + timedelta(days=days), timezone)[0]

    def longitude(clock: datetime) -> float:
        jd = julian_day(clock)
        return planetary_position(body, jd, *zodiac_frame(jd, base.zodiac == "sidereal"))[0]

    goal = longitude(native)
    instant = first_return(max(start, native), end, goal, longitude)
    chart = timed_astro(with_location(base, options.location), instant, timezone=timezone, precision="computed")
    return chart, {
        "body": PLANETS[body], "birth_degree": display_degree(goal),
        "return_degree": display_degree(longitude(instant)),
        "residual": round(signed_delta(longitude(instant), goal), 8),
        "window_start": start.isoformat(), "window_end": end.isoformat(), "window_days": days,
    }


def mapped_days(method: str, elapsed: int) -> float:
    return elapsed // MONTH_DAYS if method == "tertiary" else elapsed / YEAR_DAYS


def progression(options: AdvancedInput, natal: dict, native: datetime, elapsed: int) -> tuple[dict, dict]:
    days = mapped_days(options.method, elapsed)
    clock = native + timedelta(days=days)
    jd = julian_day(clock)
    raw = compute_positions(jd, options.zodiac, options.extras, options.node_type)
    cusps, asc, mc = natal["cusps"], natal["ascendant"], natal["midheaven"]
    details = {"elapsed_days": elapsed, "mapped_days": days, "ephemeris_utc": clock.isoformat(),
               "houses_basis": "本命宫头与四轴"}
    if options.method == "solar-arc":
        natal_jd = julian_day(native)
        sun = planetary_position("SUN", natal_jd, *zodiac_frame(natal_jd, options.zodiac == "sidereal"))[0]
        arc = normalized(raw[0]["longitude"] - sun)
        raw = [point_at(body, body["longitude"] + arc) for body in natal["planets"]]
        cusps, asc, mc = [normalized(point + arc) for point in cusps], normalized(asc + arc), normalized(mc + arc)
        details.update(solar_arc=display_degree(arc), houses_basis="本命宫头与四轴正向推移同一弧")
    return {
        **natal, "utc": None, "local_time": None, "local_date": options.target_date.isoformat(),
        "time_precision": "symbolic", **chart_geometry(raw, cusps, asc, mc, options.orb),
    }, details


def solar_altitude(jd: float, latitude: float, longitude: float) -> float:
    sun = eph.position(eph.Body.SUN, jd)
    if sun is None:
        raise ApiError(422, "ephemeris_data_unavailable", "星历缺少出生时刻的太阳数据。")
    equatorial = eph.ecliptic_to_equatorial(sun.longitude, sun.latitude, eph.ut_to_tt(jd))
    angle = radians(eph.sidereal_time(jd) + longitude - equatorial.right_ascension)
    dec, lat = radians(equatorial.declination), radians(latitude)
    sine = sin(dec) * sin(lat) + cos(dec) * cos(lat) * cos(angle)
    return degrees(asin(max(-1, min(1, sine))))


def firdaria(native: datetime, at: datetime, altitude: float, timezone: str) -> dict:
    offset = 0 if altitude >= 0 else CLASSICAL.index("MOON")
    planets = CLASSICAL[offset:] + CLASSICAL[:offset]
    periods = []
    elapsed = 0

    def boundary(years: float) -> datetime:
        return native + timedelta(days=years * YEAR_DAYS)

    zone = validate_zone(timezone)

    def segment(body: str, first: float, last: float) -> dict:
        start, end = boundary(first), boundary(last)
        return {"ruler": BODY_LABELS[body], "start": start.astimezone(zone).isoformat(),
                "end": end.astimezone(zone).isoformat(), "active": start <= at < end}

    for body in (*planets, "NORTH_NODE", "SOUTH_NODE"):
        years = FIRDARIA_YEARS[body]
        main = segment(body, elapsed, elapsed + years)
        subdivisions = []
        if body in CLASSICAL:
            index = CLASSICAL.index(body)
            for part, ruler in enumerate(CLASSICAL[index:] + CLASSICAL[:index]):
                subdivisions.append(segment(ruler, elapsed + years * part / 7, elapsed + years * (part + 1) / 7))
        periods.append({**main, "years": years, "subperiods": subdivisions})
        elapsed += years
    return {"sect": "昼盘" if altitude >= 0 else "夜盘", "solar_altitude": round(altitude, 6),
            "observation": at.astimezone(zone).isoformat(), "periods": periods}


def birthday(day: date, year: int) -> date:
    try:
        return day.replace(year=year)
    except ValueError:
        return date(year, 2, 28)


def annual_profections(natal_day: date, target: date, ascendant: float) -> dict:
    age = target.year - natal_day.year - int(target < birthday(natal_day, target.year))
    active_sign = int(ascendant // 30)
    first_age = age - age % 12
    periods = []
    for year in range(first_age, first_age + 12):
        sign = (active_sign + year) % 12
        periods.append({
            "house": year % 12 + 1, "age": year, "sign": SIGN_IDS[sign],
            "ruler": BODY_LABELS[RULERS[sign]], "active": year == age,
            "start": birthday(natal_day, natal_day.year + year).isoformat(),
            "end": birthday(natal_day, natal_day.year + year + 1).isoformat(),
        })
    return {"age": age, "ascendant_sign": SIGN_IDS[active_sign], "periods": periods}


def build_advanced(options: AdvancedInput, profiles: list) -> dict:
    members = []
    configs = []
    for person, profile in zip(filter(None, (options.first, options.second)), profiles, strict=True):
        config = natal_input(person, profile, options)
        natal = build_astro(config)
        if options.source_reading_id and person.place_source:
            natal["place_source"] = person.place_source.model_dump()
        members.append({"id": str(profile.id), "name": profile.name,
                        "birth": config.birth.model_dump(mode="json"), "chart": natal})
        configs.append(config)
    title, convention = LABELS[options.method]
    natal = members[0]["chart"]
    native = datetime.fromisoformat(natal["utc"])
    method = options.method
    chart, details = None, {}
    if method == "composite":
        chart, details = composite(natal, members[1]["chart"])
    elif method in RETURN_BODIES:
        chart, details = return_chart(options, configs[0], native)
    elif method == "relocation":
        assert options.location is not None
        chart = timed_astro(with_location(configs[0], options.location), native, timezone=options.location.timezone)
    else:
        assert options.target_date is not None
        natal_day = date.fromisoformat(natal["local_date"])
        elapsed = (options.target_date - natal_day).days
        if elapsed < 0:
            raise ApiError(422, "advanced_before_birth", "目标日期需要在出生日期当天或之后。")
        if method in PROGRESSIONS:
            chart, details = progression(options, natal, native, elapsed)
        elif method == "firdaria":
            start, end = midnight_bounds(options.target_date, natal["timezone"])
            altitude = solar_altitude(julian_day(native), natal["latitude"], natal["longitude"])
            details = firdaria(native, max(native, start + (end - start) / 2), altitude, natal["timezone"])
        else:
            details = annual_profections(natal_day, options.target_date, natal["ascendant"])

    settings = options.model_dump(mode="json", exclude={"first", "second", "method"})
    if settings["location"] and settings["location"]["place_source"] is None:
        settings["location"].pop("place_source")
    return {
        "title": title, "method": method, "convention": convention, "version": VERSION,
        "natal_version": NATAL_VERSION, "members": members, "chart": chart, "details": details,
        "settings": settings,
    }
