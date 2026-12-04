from datetime import UTC, date, datetime, time
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import exists, func, or_, select
from sqlalchemy.dialects.mysql import insert

from app.accounts.auth import Member, PublicReadIdentity
from app.accounts.models import PrivateWish, WishPrayer, WishWallBlessing, WishWallEntry
from app.community.access import lock_accounts, pair_block, viewer_id
from app.community.models import CommunityProfile
from app.community.publications import (
    ACTIVE_PUBLICATION_STATES,
    PublicationStatus,
    before_row,
    no_store,
)
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.readings.almanac import validate_date
from app.readings.bazi import local_candidates, validate_zone
from app.readings.calendar import astronomical_month, end_of_month
from app.social.access import apply_block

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


class WishPublicationOut(BaseModel):
    id: UUID
    excerpt: str
    status: PublicationStatus


class WallEntryOut(BaseModel):
    id: UUID
    excerpt: str
    created_at: datetime
    blessing_count: int
    blessed: bool
    owner: bool


class WishOut(WishInput):
    wall_excerpt: str | None = None
    wall_publication: WishPublicationOut | None = None
    blessing_count: int = 0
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


def blessing_count():
    return select(func.count()).where(WishWallBlessing.entry_id == WishWallEntry.id).scalar_subquery()


async def publications_for(db: DbSession, account: UUID, ids: list[UUID]):
    if not ids:
        return {}
    entries = (await db.execute(
        select(WishWallEntry, blessing_count()).where(WishWallEntry.account_id == account, WishWallEntry.wish_id.in_(ids))
        .order_by(WishWallEntry.created_at.desc(), WishWallEntry.id.desc())
    )).all()
    latest = {}
    for entry, count in entries:
        latest.setdefault(entry.wish_id, (entry, count))
    return latest


def project(row: PrivateWish, publication=None) -> WishOut:
    item, count = publication or (None, 0)
    return WishOut(
        wall_excerpt=item.excerpt if item and item.status == "published" else None,
        wall_publication=WishPublicationOut(id=item.id, excerpt=item.excerpt, status=item.status) if item else None,
        blessing_count=count, id=row.id, created_at=row.created_at, updated_at=row.updated_at, **row.details,
    )


async def wish_out(db: DbSession, row: PrivateWish) -> WishOut:
    return project(row, (await publications_for(db, row.account_id, [row.id])).get(row.id))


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
    rows = rows.all()
    publications = await publications_for(db, account.id, [row.id for row in rows])
    return [project(row, publications.get(row.id)) for row in rows]


@router.get("/{wish_id}")
async def get_wish(wish_id: UUID, db: DbSession, account: Member) -> WishOut:
    return await wish_out(db, await owned_wish(db, account, wish_id))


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
    return await wish_out(db, row)


@router.put("/{wish_id}")
async def edit_wish(wish_id: UUID, payload: WishInput, db: DbSession, account: Member) -> WishOut:
    row = await owned_wish(db, account, wish_id, lock=True)
    updated = wish_data(payload, row)
    if updated != row.details:
        row.details = updated
        row.updated_at = utc_now()
    await db.commit()
    return await wish_out(db, row)


@router.put("/{wish_id}/progress")
async def update_progress(wish_id: UUID, payload: WishProgress, db: DbSession, account: Member) -> WishOut:
    row = await owned_wish(db, account, wish_id, lock=True)
    if row.details.get("progress", DEFAULT_PROGRESS) != payload.progress:
        row.details = {**row.details, "progress": payload.progress}
        row.updated_at = utc_now()
    await db.commit()
    return await wish_out(db, row)


@router.delete("/{wish_id}", status_code=204)
async def delete_wish(wish_id: UUID, db: DbSession, account: Member):
    await lock_accounts(db, account.id)
    await db.delete(await owned_wish(db, account, wish_id, lock=True))
    await db.commit()

class WallPublication(BaseModel):
    model_config = ConfigDict(extra="forbid")
    excerpt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    consent: Literal[True]
    submission_id: UUID | None = None


def wall_query(viewer: UUID | None):
    suspended = exists().where(CommunityProfile.account_id == WishWallEntry.account_id, CommunityProfile.suspended.is_(True))
    query = select(WishWallEntry, blessing_count(), exists().where(
        WishWallBlessing.entry_id == WishWallEntry.id, WishWallBlessing.account_id == viewer,
    )).where(WishWallEntry.status == "published", ~suspended)
    return query.where(~pair_block(viewer, WishWallEntry.account_id)) if viewer else query


def wall_sort(query):
    return query.order_by(WishWallEntry.created_at.desc(), WishWallEntry.id.desc())


def public_entry(row, viewer: UUID | None) -> WallEntryOut:
    item, count, blessed = row
    return WallEntryOut(id=item.id, excerpt=item.excerpt, created_at=item.created_at, blessing_count=count,
                        blessed=blessed, owner=item.account_id == viewer)


async def visible_entry(db: DbSession, entry_id: UUID, viewer: UUID | None, *, lock=False):
    query = wall_query(viewer).where(WishWallEntry.id == entry_id)
    row = (await db.execute(query.with_for_update() if lock else query)).one_or_none()
    if row is None:
        raise ApiError(404, "wish_wall_unavailable", "这条公开愿望已不可访问。")
    return row


@wall_router.get("")
async def wish_wall(db: DbSession, current: PublicReadIdentity, response: Response,
                    offset: Annotated[int, Query(ge=0, le=10000)] = 0) -> list[str]:
    no_store(response)
    return [item.excerpt for item in await db.scalars(wall_sort(wall_query(viewer_id(current))).offset(offset).limit(20))]


@wall_router.get("/entries")
async def wall_entries(
    db: DbSession, current: PublicReadIdentity, response: Response, before_at: datetime | None = None,
    before_id: UUID | None = None, anchor: UUID | None = None,
) -> list[WallEntryOut]:
    no_store(response)
    viewer = viewer_id(current)
    query = wall_query(viewer)
    origin = await db.scalar(query.where(WishWallEntry.id == anchor)) if anchor and before_at is None and before_id is None else None
    boundary = before_row(WishWallEntry, origin.created_at, origin.id) if origin else before_row(WishWallEntry, before_at, before_id)
    rows = await db.execute(wall_sort(query.where(or_(WishWallEntry.id == origin.id, boundary) if origin else boundary)).limit(20))
    return [public_entry(row, viewer) for row in rows]


@wall_router.get("/entries/{entry_id}")
async def get_wall_entry(entry_id: UUID, db: DbSession, current: PublicReadIdentity, response: Response) -> WallEntryOut:
    no_store(response)
    viewer = viewer_id(current)
    return public_entry(await visible_entry(db, entry_id, viewer), viewer)


@wall_router.put("/entries/{entry_id}/blessing")
async def bless_wall_entry(entry_id: UUID, db: DbSession, account: Member, response: Response) -> WallEntryOut:
    no_store(response)
    item, _, _ = await visible_entry(db, entry_id, account.id)
    await lock_accounts(db, account.id, item.account_id)
    item, _, _ = await visible_entry(db, entry_id, account.id, lock=True)
    if item.account_id == account.id:
        raise ApiError(422, "wish_wall_self_blessing", "只能为其他人的公开愿望送祝福。")
    stmt = insert(WishWallBlessing).values(entry_id=entry_id, account_id=account.id)
    await db.execute(stmt.on_duplicate_key_update(entry_id=WishWallBlessing.entry_id))
    result = public_entry(await visible_entry(db, entry_id, account.id), account.id)
    await db.commit()
    return result


@wall_router.put("/entries/{entry_id}/block", status_code=204)
async def block_wall_author(entry_id: UUID, db: DbSession, account: Member):
    item = await db.get(WishWallEntry, entry_id)
    if not item or item.account_id == account.id:
        raise ApiError(404, "wish_wall_unavailable", "这条公开愿望已不可访问。")
    await lock_accounts(db, account.id, item.account_id)
    await visible_entry(db, entry_id, account.id, lock=True)
    await apply_block(db, account.id, item.account_id, anonymous=True)
    await db.commit()


async def latest_publication(db: DbSession, row: PrivateWish):
    return await db.scalar(select(WishWallEntry).where(WishWallEntry.account_id == row.account_id, WishWallEntry.wish_id == row.id)
                           .order_by(WishWallEntry.created_at.desc(), WishWallEntry.id.desc()).limit(1).with_for_update())


@router.put("/{wish_id}/wall")
async def publish_excerpt(wish_id: UUID, payload: WallPublication, db: DbSession, account: Member) -> WishOut:
    await lock_accounts(db, account.id)
    row = await owned_wish(db, account, wish_id, lock=True)
    previous = await latest_publication(db, row)
    if payload.submission_id is not None:
        replay = await db.get(WishWallEntry, payload.submission_id)
        if replay is not None:
            if (replay.account_id, replay.wish_id, replay.excerpt) != (row.account_id, row.id, payload.excerpt):
                raise ApiError(409, "wish_wall_request_conflict", "此提交编号已用于另一条摘句。")
            return await wish_out(db, row)
    if previous and previous.status in ACTIVE_PUBLICATION_STATES:
        if previous.excerpt != payload.excerpt:
            raise ApiError(409, "wish_wall_active", "请先撤回当前摘句，再提交另一句。")
        return await wish_out(db, row)
    identifier = payload.submission_id or uuid4()
    stmt = insert(WishWallEntry).values(
        id=identifier, account_id=row.account_id, wish_id=row.id, status="pending", excerpt=payload.excerpt,
    )
    await db.execute(stmt.on_duplicate_key_update(id=WishWallEntry.id))
    applied = await db.get(WishWallEntry, identifier)
    if not applied or (applied.account_id, applied.wish_id, applied.excerpt) != (row.account_id, row.id, payload.excerpt):
        raise ApiError(409, "wish_wall_request_conflict", "此提交编号已用于另一条摘句。")
    await db.commit()
    return await wish_out(db, row)


@router.delete("/{wish_id}/wall")
async def withdraw_excerpt(wish_id: UUID, db: DbSession, account: Member) -> WishOut:
    await lock_accounts(db, account.id)
    row = await owned_wish(db, account, wish_id, lock=True)
    previous = await latest_publication(db, row)
    if previous and previous.status in ACTIVE_PUBLICATION_STATES:
        previous.status, previous.updated_at = "withdrawn", utc_now()
    await db.commit()
    return await wish_out(db, row)
