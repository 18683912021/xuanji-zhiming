from datetime import datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, model_validator
from sqlalchemy import delete, select

from app.accounts.auth import Member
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
    include_summary: bool = True

    @model_validator(mode="after")
    def one_source(self) -> "ShareInput":
        if sum((self.reading_id is not None, self.report_id is not None, self.birthday)) != 1:
            raise ValueError("请选择一种分享内容。")
        return self


class SharePreview(BaseModel):
    title: str
    summary: str


class ShareOut(SharePreview):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    expires_at: datetime


def summary(reading: Reading) -> str:
    # A public share is built from an allowlist, not the private request/result snapshot.
    if reading.kind in ("tarot", "daily"):
        return "、".join(card["name"] for card in reading.result["cards"])
    if reading.kind == "oracle":
        return reading.result["verse"]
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
        title, excerpt = "解读报告", f"一份{report.category}主题报告，共 {len(report.sections)} 个章节。"
    else:
        title, excerpt = "生日祝福", "愿新的日子有值得期待的发现。"
    return SharePreview(title=title, summary=excerpt if payload.include_summary else ""), reading_id


@router.post("/preview")
async def preview_share(payload: ShareInput, db: DbSession, account: Member) -> SharePreview:
    preview, _ = await share_contents(payload, db, account)
    return preview


@router.get("")
async def list_shares(
    db: DbSession, account: Member, limit: Annotated[int, Query(ge=1, le=100)] = 50
) -> list[ShareOut]:
    entries = await db.scalars(
        select(ReadingShare)
        .where(ReadingShare.account_id == account.id, ReadingShare.expires_at > utc_now())
        .order_by(ReadingShare.created_at.desc(), ReadingShare.id.desc())
        .limit(limit)
    )
    return [ShareOut.model_validate(entry) for entry in entries]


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
async def inspect_share(share_id: UUID, db: DbSession) -> ShareOut:
    entry = await db.scalar(
        select(ReadingShare).where(ReadingShare.id == share_id, ReadingShare.expires_at > utc_now())
    )
    if entry is None:
        raise ApiError(404, "share_not_found", "分享已过期或已撤回。")
    return ShareOut.model_validate(entry)


@router.delete("/{share_id}", status_code=204)
async def revoke(share_id: UUID, db: DbSession, account: Member):
    await db.execute(
        delete(ReadingShare).where(
            ReadingShare.id == share_id, ReadingShare.account_id == account.id
        )
    )
    await db.commit()
