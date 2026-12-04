from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, ConfigDict, model_validator
from sqlalchemy import case, select, update

from app.accounts.auth import Member
from app.accounts.models import AccountCalendarEvent
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.readings.models import Reading, ReadingReport, ReadingShare
from app.readings.router import READING_TITLES as TITLES
from app.readings.router import owned_reading

router = APIRouter(prefix="/shares", tags=["分享"])

class ShareInput(BaseModel):
    reading_id: UUID | None = None
    report_id: UUID | None = None
    birthday: bool = False
    event_id: UUID | None = None
    include_summary: bool = True

    @model_validator(mode="after")
    def one_source(self) -> "ShareInput":
        if sum((self.reading_id is not None, self.report_id is not None, self.birthday)) != 1:
            raise ValueError("请选择一种分享内容。")
        if self.event_id is not None and not self.birthday:
            raise ValueError("生日分享需要选择一条生日事件。")
        return self


class SharePreview(BaseModel):
    title: str
    summary: str


class ShareOut(SharePreview):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    expires_at: datetime


class ManagedShareOut(ShareOut):
    state: Literal["active", "expired", "revoked"]


def summary(reading: Reading) -> str:
    # A public share is built from an allowlist, not the private request/result snapshot.
    if reading.kind in ("tarot", "daily"):
        return "、".join(card["name"] for card in reading.result["cards"])
    if reading.kind == "oracle":
        return reading.result["verse"]
    if reading.kind == "book":
        return reading.result["answer"]
    if reading.kind == "liuyao":
        result = reading.result
        return result["hexagram"] + (
            " → " + result["changed_hexagram"] if result["changed_hexagram"] else " · 静卦"
        )
    return "本次完成了" + TITLES[reading.kind] + "体验。"


async def share_contents(
    payload: ShareInput, db: DbSession, account: Member
) -> tuple[SharePreview, UUID | None]:
    reading_id = payload.reading_id
    if reading_id is not None:
        reading = await owned_reading(db, account, reading_id)
        title, excerpt = TITLES[reading.kind], summary(reading)
    elif payload.report_id is not None:
        report = await db.scalar(
            select(ReadingReport).where(
                ReadingReport.id == payload.report_id, ReadingReport.account_id == account.id
            )
        )
        if report is None:
            raise ApiError(404, "report_not_found", "这份报告不存在。")
        if report.reading_id is None:
            raise ApiError(409, "report_source_missing", "原始记录已删除，报告摘要无法分享。")
        reading_id = report.reading_id
        title, excerpt = report.title, f"{report.category}主题 · {len(report.sections)} 个章节"
    else:
        if payload.event_id is not None:
            event = await db.get(AccountCalendarEvent, (account.id, payload.event_id))
            if event is None or not event.details.get("birthday"):
                raise ApiError(404, "birthday_not_found", "这条生日事件不可用。")
        title, excerpt = "生日祝福", "愿新的日子有值得期待的发现。"
    return SharePreview(title=title, summary=excerpt if payload.include_summary else ""), reading_id


@router.post("/preview")
async def preview_share(payload: ShareInput, db: DbSession, account: Member) -> SharePreview:
    preview, _ = await share_contents(payload, db, account)
    return preview


@router.get("")
async def list_shares(
    db: DbSession, account: Member, limit: Annotated[int, Query(ge=1, le=100)] = 50,
    include_inactive: bool = False,
) -> list[ManagedShareOut]:
    now = utc_now()
    rank = case((ReadingShare.revoked_at.is_not(None), 2), (ReadingShare.expires_at <= now, 1), else_=0)
    query = select(ReadingShare).where(ReadingShare.account_id == account.id)
    if not include_inactive:
        query = query.where(ReadingShare.revoked_at.is_(None), ReadingShare.expires_at > now)
    entries = await db.scalars(query.order_by(rank, ReadingShare.created_at.desc(), ReadingShare.id.desc()).limit(limit))
    return [ManagedShareOut(**ShareOut.model_validate(row).model_dump(),
                            state="revoked" if row.revoked_at else "expired" if row.expires_at <= now else "active") for row in entries]


@router.post("", status_code=201)
async def publish(payload: ShareInput, db: DbSession, account: Member) -> ShareOut:
    preview, reading_id = await share_contents(payload, db, account)
    entry = ReadingShare(
        reading_id=reading_id,
        report_id=payload.report_id,
        account_id=account.id,
        **preview.model_dump(),
        expires_at=utc_now() + timedelta(days=7),
    )
    db.add(entry)
    await db.commit()
    return ShareOut.model_validate(entry)


@router.get("/{share_id}")
async def inspect_share(share_id: UUID, db: DbSession, response: Response) -> ShareOut:
    response.headers["Cache-Control"] = "no-store"
    entry = await db.get(ReadingShare, share_id)
    if entry is None:
        raise ApiError(404, "share_not_found", "无法找到此分享，请核对链接是否完整。")
    if entry.revoked_at is not None:
        raise ApiError(404, "share_revoked", "分享者已撤回此链接。")
    if entry.expires_at <= utc_now():
        raise ApiError(404, "share_expired", "这条分享已到期。")
    return ShareOut.model_validate(entry)


@router.delete("/{share_id}", status_code=204)
async def revoke(share_id: UUID, db: DbSession, account: Member):
    await db.execute(
        update(ReadingShare).where(ReadingShare.id == share_id, ReadingShare.account_id == account.id,
                                   ReadingShare.revoked_at.is_(None)).values(revoked_at=utc_now())
    )
    await db.commit()
