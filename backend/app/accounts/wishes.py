from datetime import UTC, date, datetime, time
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert

from app.accounts.auth import Member
from app.accounts.models import PrivateWish, WishPrayer
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.readings.almanac import validate_date
from app.readings.bazi import local_candidates, validate_zone
from app.readings.calendar import astronomical_month, end_of_month

router = APIRouter(prefix="/me/wishes", tags=["私人许愿"])
wall_router = APIRouter(prefix="/wish-wall", tags=["愿望墙"])
PRAYER_ZONE = ZoneInfo("Asia/Shanghai")
type Star = Literal["月亮", "金星", "木星", "织女星"]
type Theme = Literal["爱情", "事业", "人际", "选择", "自我探索", "今日指引"]
type Progress = Literal["not_started", "in_progress", "completed"]
DEFAULT_PROGRESS = "not_started"


class Timing(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: date
    timezone: Annotated[str, Field(max_length=64)] = "Asia/Shanghai"
    clock: time = time(20)

    @model_validator(mode="after")
    def valid(self):
        validate_date(self.day)
        validate_zone(self.timezone)
        if self.clock.tzinfo is not None or self.clock.second or self.clock.microsecond:
            raise ValueError("请使用不含时区的当地时间，精确到分钟。")
        return self


class WishInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=300)]
    theme: Theme = "自我探索"
    star: Star = "月亮"
    color: Literal["星雾紫", "玄夜金", "紫微光"] = "星雾紫"
    timing: Timing
    slot_id: Annotated[str, Field(max_length=40)] | None = None
    visibility_preference: Literal["private", "review_later"] = "private"
    action: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    review_on: date | None = None


class WishSlot(BaseModel):
    id: str
    kind: Literal["phase", "plan"]
    name: str
    utc: datetime
    local: str
    date: date
    precision: str
    source: dict


class WishOut(WishInput):
    wall_excerpt: str | None = None
    id: UUID
    slot: WishSlot | None
    created_at: datetime
    updated_at: datetime
    progress: Progress = DEFAULT_PROGRESS


class WishProgress(BaseModel):
    model_config = ConfigDict(extra="forbid")

    progress: Progress


class PrayerOut(BaseModel):
    day: date
    joined_at: datetime | None


@router.get("/prayer")
async def prayer_status(db: DbSession, account: Member) -> PrayerOut:
    day = utc_now().astimezone(PRAYER_ZONE).date()
    row = await db.get(WishPrayer, (account.id, day))
    return PrayerOut(day=day, joined_at=row.joined_at if row else None)


@router.put("/prayer")
async def join_prayer(db: DbSession, account: Member) -> PrayerOut:
    now = utc_now()
    day = now.astimezone(PRAYER_ZONE).date()
    action = insert(WishPrayer).values(account_id=account.id, day=day, joined_at=now)
    await db.execute(action.on_duplicate_key_update(day=WishPrayer.day))
    row = await db.get(WishPrayer, (account.id, day), with_for_update=True)
    result = PrayerOut(day=day, joined_at=row.joined_at)
    await db.commit()
    return result


def reference_slots(star: Star, day: date, zone: ZoneInfo, clock: time) -> list[dict]:
    if star == "月亮":
        first = day.replace(day=1)
        following = end_of_month(first)
        events = [
            item for month in (first, following) if month.year <= 2099
            for item in astronomical_month(month.year, month.month, zone)
            if item["kind"] == "phase" and item["date"] >= day.isoformat()
        ]
        return events[:3]
    candidates = local_candidates(datetime.combine(day, clock), zone)
    if len(candidates) != 1:
        raise ApiError(422, "ambiguous_wish_time", "该时区的当地时间遇到换钟，请另选一个时间。")
    local = candidates[0]
    instant = local.astimezone(UTC)
    return [{
        "id": f"plan-{instant:%Y%m%dT%H%M%SZ}", "kind": "plan", "name": "自选记录时段",
        "utc": instant.isoformat(), "local": local.isoformat(), "date": day.isoformat(),
        "precision": "minute", "source": {"name": "用户选择的日期和时刻", "version": "wish-plan-1"},
    }]


@router.get("/reference-times")
def reference_times(
    star: Star, day: date, timezone: Annotated[str, Query(max_length=64)] = "Asia/Shanghai",
    clock: Annotated[str, Query(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")] = "20:00",
) -> list[WishSlot]:
    validate_date(day)
    try:
        zone = validate_zone(timezone)
    except ValueError as cause:
        raise ApiError(422, "invalid_timezone", "请输入有效的 IANA 时区。") from cause
    return [WishSlot(**item) for item in reference_slots(star, day, zone, time.fromisoformat(clock))]


def wish_data(payload: WishInput, existing: PrivateWish | None = None) -> dict:
    details = payload.model_dump(mode="json")
    previous = existing.details if existing else {}
    if "review_on" not in payload.model_fields_set:
        details["review_on"] = previous.get("review_on")
    if details["review_on"] is None:
        details.pop("review_on")
    if "action" not in payload.model_fields_set and "action" in previous:
        details["action"] = previous["action"]
    if not details["action"] and "action" not in previous:
        details.pop("action")
    if "progress" in previous:
        details["progress"] = previous["progress"]
    reference = None
    if payload.slot_id:
        if existing and all(existing.details[key] == details[key] for key in ("star", "slot_id", "timing")):
            reference = existing.details["slot"]
        else:
            timing = payload.timing
            reference = next((item for item in reference_slots(
                payload.star, timing.day, validate_zone(timing.timezone), timing.clock,
            ) if item["id"] == payload.slot_id), None)
            if reference is None:
                raise ApiError(422, "wish_slot_unavailable", "所选参考时段不在这次查询结果中，请重新选择。")
    return {**details, "slot": reference}


def project(row: PrivateWish) -> WishOut:
    return WishOut(wall_excerpt=row.wall_excerpt, id=row.id, created_at=row.created_at, updated_at=row.updated_at, **row.details)


async def owned_wish(db: DbSession, account: Member, wish_id: UUID, *, lock=False) -> PrivateWish:
    query = select(PrivateWish).where(PrivateWish.account_id == account.id, PrivateWish.id == wish_id)
    row = await db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise ApiError(404, "wish_not_found", "愿望不存在或已删除。")
    return row


@router.get("")
async def list_wishes(
    db: DbSession, account: Member, limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0, day: date | None = None,
) -> list[WishOut]:
    query = select(PrivateWish).where(PrivateWish.account_id == account.id)
    if day is not None:
        validate_date(day)
        query = query.where(PrivateWish.details["timing"]["day"].as_string() == day.isoformat())
    rows = await db.scalars(query.order_by(PrivateWish.updated_at.desc(), PrivateWish.id).limit(limit).offset(offset))
    return [project(row) for row in rows]


@router.get("/{wish_id}")
async def get_wish(wish_id: UUID, db: DbSession, account: Member) -> WishOut:
    return project(await owned_wish(db, account, wish_id))


@router.post("/{wish_id}", status_code=201)
async def create_wish(wish_id: UUID, payload: WishInput, db: DbSession, account: Member) -> WishOut:
    # Keep the request fingerprint of older drafts that had no action field.
    omitted = {field for field in ("action", "review_on") if not getattr(payload, field)}
    original = payload.model_dump_json(exclude=omitted)
    fingerprint = sha256(original.encode()).hexdigest()
    row = await db.get(PrivateWish, (account.id, wish_id))
    if row is None:
        await db.execute(insert(PrivateWish).values(
            account_id=account.id, id=wish_id, creation_hash=fingerprint, details=wish_data(payload),
        ).on_duplicate_key_update(id=PrivateWish.id))
        row = await owned_wish(db, account, wish_id, lock=True)
    if row.creation_hash != fingerprint:
        raise ApiError(409, "wish_request_conflict", "此次保存编号已用于另一份愿望。")
    await db.commit()
    return project(row)


@router.put("/{wish_id}")
async def edit_wish(wish_id: UUID, payload: WishInput, db: DbSession, account: Member) -> WishOut:
    row = await owned_wish(db, account, wish_id, lock=True)
    updated = wish_data(payload, row)
    if updated != row.details:
        row.details = updated
        row.updated_at = utc_now()
    await db.commit()
    return project(row)


@router.put("/{wish_id}/progress")
async def update_progress(wish_id: UUID, payload: WishProgress, db: DbSession, account: Member) -> WishOut:
    row = await owned_wish(db, account, wish_id, lock=True)
    if row.details.get("progress", DEFAULT_PROGRESS) != payload.progress:
        row.details = {**row.details, "progress": payload.progress}
        row.updated_at = utc_now()
    await db.commit()
    return project(row)


@router.delete("/{wish_id}", status_code=204)
async def delete_wish(wish_id: UUID, db: DbSession, account: Member):
    await db.delete(await owned_wish(db, account, wish_id, lock=True))
    await db.commit()

class WallPublication(BaseModel):
    model_config = ConfigDict(extra="forbid")
    excerpt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    consent: Literal[True]


@wall_router.get("")
async def wish_wall(db: DbSession, offset: Annotated[int, Query(ge=0, le=10000)] = 0) -> list[str]:
    excerpts = await db.scalars(select(PrivateWish.wall_excerpt).where(
        PrivateWish.wall_at.is_not(None), PrivateWish.wall_excerpt.is_not(None),
    ).order_by(PrivateWish.wall_at.desc(), PrivateWish.id.desc(), PrivateWish.account_id.desc()).offset(offset).limit(20))
    return list(excerpts)


@router.put("/{wish_id}/wall")
async def publish_excerpt(wish_id: UUID, payload: WallPublication, db: DbSession, account: Member) -> WishOut:
    row = await owned_wish(db, account, wish_id, lock=True)
    if row.wall_excerpt != payload.excerpt:
        row.wall_excerpt = payload.excerpt
        row.wall_at = utc_now()
    await db.commit()
    return project(row)


@router.delete("/{wish_id}/wall")
async def withdraw_excerpt(wish_id: UUID, db: DbSession, account: Member) -> WishOut:
    row = await owned_wish(db, account, wish_id, lock=True)
    row.wall_excerpt = None
    row.wall_at = None
    await db.commit()
    return project(row)
