from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import delete, select
from sqlalchemy.dialects.mysql import insert

from app.accounts.auth import Member
from app.accounts.models import AccountCalendarEvent, BirthProfile
from app.benefits.quota import lock_account
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.readings.almanac import validate_date
from app.readings.bazi import BirthInput, solar_date, validate_zone
from app.social.inbox import put_notice, remove_notice

router = APIRouter(prefix="/me/events", tags=["私人日历"])


class LunarDay(BaseModel):
    year: Annotated[int, Field(ge=1901, le=2099)]
    month: Annotated[int, Field(ge=1, le=12)]
    day: Annotated[int, Field(ge=1, le=30)]
    leap_month: bool = False


class EventFields(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=48)]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    date: date
    repeat: Literal["单次", "每周", "每月", "每年"] = "单次"
    overflow: Literal["skip", "last_day"] = "skip"
    birthday: bool = False
    reminder: bool = False
    timezone: Annotated[str, Field(max_length=64)] = "Asia/Shanghai"
    lunar: LunarDay | None = None
    source_profile_id: UUID | None = None


class EventInput(EventFields):
    @model_validator(mode="after")
    def normalize_date(self):
        validate_zone(self.timezone)
        if self.lunar is not None:
            self.date = solar_date(BirthInput(calendar="lunar", timezone=self.timezone, **self.lunar.model_dump()))
        validate_date(self.date)
        return self


class EventOut(EventFields):
    id: UUID
    source_profile_name: str | None = None


@router.get("")
async def events(db: DbSession, account: Member) -> list[EventOut]:
    rows = await db.scalars(
        select(AccountCalendarEvent).where(AccountCalendarEvent.account_id == account.id)
        .order_by(AccountCalendarEvent.updated_at.desc(), AccountCalendarEvent.id)
    )
    return [EventOut(id=row.id, **row.details) for row in rows]


@router.put("/{event_id}")
async def put_event(event_id: UUID, payload: EventInput, db: DbSession, account: Member) -> EventOut:
    name = None
    address = (AccountCalendarEvent.account_id == account.id, AccountCalendarEvent.id == event_id)
    if payload.source_profile_id is not None and payload.birthday:
        await lock_account(db, account.id)
    previous = None
    if payload.source_profile_id is not None or "note" not in payload.model_fields_set:
        previous = await db.scalar(select(AccountCalendarEvent).where(*address).with_for_update())
    if payload.source_profile_id is not None:
        if payload.birthday:
            existing = await db.scalar(select(AccountCalendarEvent.id).where(
                AccountCalendarEvent.account_id == account.id, AccountCalendarEvent.id != event_id,
                AccountCalendarEvent.details["birthday"].as_boolean().is_(True),
                AccountCalendarEvent.details["source_profile_id"].as_string() == str(payload.source_profile_id),
            ).limit(1).with_for_update())
            if existing is not None:
                raise ApiError(409, "birthday_already_imported", "这份出生档案的生日已经导入，请编辑已有事件。")
        if previous is not None and previous.details.get("source_profile_id") == str(payload.source_profile_id):
            name = previous.details.get("source_profile_name")
        else:
            name = await db.scalar(select(BirthProfile.name).where(
                BirthProfile.account_id == account.id, BirthProfile.id == payload.source_profile_id,
            ))
            if name is None:
                raise ApiError(404, "profile_not_found", "出生档案已删除或不可访问。")
    details = {**payload.model_dump(mode="json"), "source_profile_name": name}
    if previous is not None and "note" not in payload.model_fields_set:
        details["note"] = previous.details.get("note", "")
    statement = insert(AccountCalendarEvent).values(
        account_id=account.id, id=event_id, details=details, updated_at=utc_now(),
    )
    await db.execute(statement.on_duplicate_key_update(details=details, updated_at=statement.inserted.updated_at))
    if payload.reminder:
        await put_notice(db, account.id, "activity", "calendar_event", event_id,
                         "私人事件提醒 · " + payload.title, f"{payload.date.isoformat()} · {payload.timezone}")
    else:
        await remove_notice(db, account.id, "calendar_event", event_id)
    await db.commit()
    return EventOut(id=event_id, **details)


@router.delete("/{event_id}", status_code=204)
async def delete_event(event_id: UUID, db: DbSession, account: Member):
    await db.execute(delete(AccountCalendarEvent).where(
        AccountCalendarEvent.account_id == account.id, AccountCalendarEvent.id == event_id,
    ))
    await remove_notice(db, account.id, "calendar_event", event_id)
    await db.commit()
