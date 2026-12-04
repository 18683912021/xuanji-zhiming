import json
import unicodedata
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.core.beijing_time import BEIJING_TIME_ZONE
from app.readings.bazi import BirthInput, validate_zone

CATALOG_VERSION = "geonames-cities15000-2026-11-30"
CITIES = {row["id"]: row for row in json.loads(Path(__file__).with_name("astro_cities.json").read_text())}
DOMESTIC = {"CN", "HK", "MO", "TW"}
POPULAR = (1816670, 1796236, 1791247, 1850147, 2643743, 5128581)


def search_key(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold().removesuffix("市"))
    return "".join(char for char in value if char.isalnum())


def search_places(query: str, domestic: bool = False) -> list[dict]:
    key = search_key(query.strip())
    if not key:
        return [CITIES[city_id] for city_id in POPULAR if not domestic or CITIES[city_id]["country"] in DOMESTIC]
    results = []
    for city in CITIES.values():
        if domestic and city["country"] not in DOMESTIC:
            continue
        names = [search_key(city["name"]), search_key(city["english"])]
        if city["id"] == 1529102:
            names.append("urumqi")
        matches = [name for name in names if key in name]
        if matches:
            results.append((min(0 if name == key else 1 if name.startswith(key) else 2 for name in matches), city))
    return [city for _, city in sorted(results, key=lambda item: item[0])[:12]]


class PlaceSource(BaseModel):
    source: Literal["geonames", "manual"]
    precision: Literal["city", "coordinates"]
    id: int | None = None
    version: str | None = None


def validate_place(reference: PlaceSource | None, latitude, longitude, zone: str) -> None:
    if reference is None:
        return
    if reference.source == "manual":
        if reference.precision != "coordinates" or reference.id is not None or reference.version is not None:
            raise ValueError("手填地点需标为自填坐标。")
    else:
        city = CITIES.get(reference.id)
        if (not city or reference.precision != "city" or reference.version != CATALOG_VERSION
                or (latitude, longitude) != (city["latitude"], city["longitude"])
                or (zone != city["timezone"] and (zone != BEIJING_TIME_ZONE or city["country"] not in DOMESTIC))):
            raise ValueError("地点数据已变化，请重新选择城市或使用手填坐标。")
    if latitude is None or longitude is None:
        raise ValueError("请同时填写经度和纬度。")


class PlaceLocation(BaseModel):
    place: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    latitude: Annotated[float, Field(gt=-90, lt=90, allow_inf_nan=False)] | None = None
    longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)] | None = None
    timezone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)] = BEIJING_TIME_ZONE
    place_source: PlaceSource | None = None

    @model_validator(mode="after")
    def check_location(self):
        validate_zone(self.timezone)
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("请同时填写经度和纬度。")
        validate_place(self.place_source, self.latitude, self.longitude, self.timezone)
        return self


def birth_precision(birth: BirthInput, precision: str | None) -> Literal["minute", "second"] | None:
    clock = birth.birth_time
    if clock is None:
        return None
    if clock.second or clock.microsecond or precision == "second":
        return "second"
    return "minute"
