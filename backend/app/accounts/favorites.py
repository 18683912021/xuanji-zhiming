import json
from datetime import date as calendar_date
from datetime import timedelta
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert

from app.accounts.auth import Member
from app.accounts.models import AccountFavorite, BirthProfile
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.readings.bazi import validate_zone
from app.readings.fortune import FortunePeriod, window
from app.readings.models import Reading
from app.readings.router import Sign
from app.readings.rules import light_catalog

router = APIRouter(prefix="/me/favorites", tags=["收藏"])


with (Path(__file__).parents[1] / "readings" / "culture_atlas_v1.json").open(encoding="utf-8") as file:
    _atlases = json.load(file)
CULTURE_TITLES = {
    (kind, entry["id"]): atlas["title"] + " · " + entry["term"]
    for kind, atlas in _atlases.items() for entry in atlas["entries"]
}


class FavoriteTarget(BaseModel):
    category: Literal["reading", "catalog", "fortune", "calendar"]
    id: UUID | None = None
    sign: Sign | None = None
    topic: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,31}$")] | None = None
    entry: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,31}$")] | None = None
    view: Literal["face", "palm", "calendar", "star", "perpetual", "almanac", "auspicious", "terms", "fortune", "personal"] | None = None
    date: calendar_date | None = None
    period: FortunePeriod | None = None
    revision: Annotated[int, Field(ge=1, le=999999)] | None = None
    timezone: Annotated[str, StringConstraints(max_length=64)] | None = None

    @field_validator("period")
    @classmethod
    def normalize_today(cls, value):
        return None if value == "today" else value

    @model_validator(mode="after")
    def check_target(self):
        if self.entry is not None:
            valid = (self.category == "catalog" and self.view in ("face", "palm")
                     and self.sign is self.topic is self.id is self.date is None)
        elif self.category == "reading":
            valid = self.id is not None and self.view is self.sign is self.date is None
        elif self.category == "catalog":
            valid = (self.sign is None) != (self.topic is None) and self.view is self.id is self.date is None
        elif self.category == "fortune":
            valid = self.date is not None and (
                (self.view == "fortune" and self.sign is not None and self.id is None)
                or (self.view == "personal" and self.id is not None and self.sign is None)
            )
        else:
            valid = self.date is not None and self.id is self.sign is None and self.view in (
                "calendar", "star", "perpetual", "almanac", "auspicious", "terms",
            )
        if self.topic is not None and self.category != "catalog":
            valid = False
        if not valid or (self.period is not None and (self.category != "fortune" or self.view != "fortune")):
            raise ValueError("此收藏目标无效。")
        if self.revision is not None or self.timezone is not None:
            if self.view != "fortune" or self.revision is None or not self.timezone or self.date is None:
                raise ValueError("运势版次收藏需包含周期起日与时区。")
            validate_zone(self.timezone)
            if not 1901 <= self.date.year <= 2099:
                raise ValueError("运势日期超出支持范围。")
            period = self.period or "today"
            anchor = self.date - timedelta(days=1) if period == "tomorrow" else self.date
            if window(anchor, period)[1] != self.date:
                raise ValueError("运势收藏日期应为周期起日。")
        return self

    @property
    def key(self) -> str:
        if self.entry:
            return f"atlas:{self.view}:{self.entry}"
        if self.topic:
            return "topic:" + self.topic
        key = ":".join(str(value) for value in (self.view, self.date, self.id, self.sign, self.period) if value is not None)
        if self.revision is not None:
            return "edition:" + sha256(f"{key}:{self.revision}:{self.timezone}".encode()).hexdigest()
        return key


class FavoriteChange(BaseModel):
    target: FavoriteTarget
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    active: bool = True
    migrate: bool = False


class FavoriteOut(BaseModel):
    target: FavoriteTarget
    title: str
    available: bool


@router.get("")
async def favorites(db: DbSession, account: Member) -> list[FavoriteOut]:
    rows = (await db.scalars(
        select(AccountFavorite).where(AccountFavorite.account_id == account.id, AccountFavorite.active)
        .order_by(AccountFavorite.updated_at.desc(), AccountFavorite.category, AccountFavorite.target_id)
    )).all()
    targets = [FavoriteTarget.model_validate(row.target) for row in rows]
    reading_ids = [target.id for target in targets if target.category == "reading"]
    profile_ids = [target.id for target in targets if target.view == "personal"]
    owned_readings = set(await db.scalars(
        select(Reading.id).where(Reading.account_id == account.id, Reading.id.in_(reading_ids))
    )) if reading_ids else set()
    owned_profiles = set(await db.scalars(
        select(BirthProfile.id).where(BirthProfile.account_id == account.id, BirthProfile.id.in_(profile_ids))
    )) if profile_ids else set()
    return [
        FavoriteOut(target=target, title=row.title, available=(
            target.id in owned_readings if target.category == "reading"
            else target.id in owned_profiles if target.view == "personal"
            else (not target.entry or (target.view, target.entry) in CULTURE_TITLES)
        ))
        for row, target in zip(rows, targets, strict=True)
    ]


@router.put("", status_code=204)
async def change_favorite(payload: FavoriteChange, db: DbSession, account: Member):
    target = payload.target
    title = payload.title
    if target.entry:
        canonical = CULTURE_TITLES.get((target.view, target.entry))
        if payload.active and not canonical:
            raise ApiError(404, "favorite_target_not_found", "图鉴条目已更新，请重新选择。")
        title = canonical or "已下架图鉴条目"
    if payload.active and target.topic and not any(item["id"] == target.topic for item in light_catalog["topics"]):
        raise ApiError(404, "favorite_target_not_found", "专题不可访问。")
    if payload.active and target.id:
        model = Reading if target.category == "reading" else BirthProfile
        found = await db.scalar(select(model.id).where(model.account_id == account.id, model.id == target.id))
        if found is None:
            raise ApiError(404, "favorite_target_not_found", "收藏目标已删除或不可访问。")

    statement = insert(AccountFavorite).values(
        account_id=account.id, category=target.category, target_id=target.key,
        target=target.model_dump(mode="json", exclude_none=True), title=title, active=payload.active, updated_at=utc_now(),
    )
    updates = {"target_id": AccountFavorite.target_id} if payload.migrate else {
        "active": payload.active, "title": title, "updated_at": utc_now(),
    }
    await db.execute(statement.on_duplicate_key_update(**updates))
    await db.commit()
