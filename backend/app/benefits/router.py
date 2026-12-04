from datetime import datetime, timedelta
from secrets import token_hex
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.accounts.auth import Member
from app.agent.models import Conversation, Turn
from app.benefits.models import BenefitAccount, QuotaEntry, StarEntry
from app.benefits.quota import (
    PAID_REPORT_POLISH,
    FREE_LIMITS,
    TRIAL_DAYS,
    TRIAL_LIMITS,
    QuotaKind,
    has_unlimited_quota,
    lock_account,
    polish_credit_balance,
    quota_rows,
    window,
)
from app.payments.service import report_offer
from app.benefits.rewards import CHECK_IN_COINS, REFERRAL_COINS, post_stars
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.readings.models import ReadingReport


def private_response(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/me/benefits", tags=["权益与星币"], dependencies=[Depends(private_response)])
type Limit = Annotated[int, Query(ge=1, le=60)]
type Offset = Annotated[int, Query(ge=0, le=10000)]

QUOTA_REASONS = {
    "assistant_answer": "AI 对话回答", "deep_reading": "深度解读", "report_base": "生成基础报告",
    "report_polish": "AI 阅读提示", PAID_REPORT_POLISH: "使用已购报告精修次数",
}
QUOTA_OUTCOMES = {
    "interrupted": "用户停止生成", "model_timeout": "生成超时", "model_failed": "生成失败",
    "model_limit": "超出本轮分析范围", "model_unverified": "回答依据校验失败",
    "expired": "请求占用超时，额度已恢复", "report_polish_failed": "阅读提示未通过核对",
    "report_source_missing": "原始资料已移除", "report_not_found": "报告已删除",
    "report_generation_failed": "报告生成失败，额度已释放", "report_reused": "已回读相同版本",
    "report_timeout": "报告生成超时，额度已释放",
    "report_credit_refunded": "精修次数已退款",
}
STAR_REASONS = {"checkin": "每日签到", "referral": "好友完成新账号注册"}


async def plan_row(db: DbSession, owner) -> BenefitAccount:
    row = await db.get(BenefitAccount, owner)
    if row is None:
        row = BenefitAccount(account_id=owner)
        db.add(row)
    return row


async def overview(db: DbSession, account: Member, request: Request, now: datetime) -> dict:
    owner = account.id
    settings = request.app.state.settings
    unlimited = has_unlimited_quota(account, settings)
    day = window(now)[0]
    info = await db.get(BenefitAccount, owner)
    balance = await db.scalar(select(func.coalesce(func.sum(StarEntry.delta), 0)).where(StarEntry.account_id == owner))
    template = select(StarEntry.id).where(StarEntry.account_id == owner)
    checked_in = await db.scalar(template.where(StarEntry.kind == "checkin", StarEntry.reference == str(day))) is not None
    invites = await db.scalar(select(func.count()).select_from(StarEntry).where(
        StarEntry.account_id == owner, StarEntry.kind == "referral",
    ))
    subscription = "unused"
    if info and info.trial_ends_at:
        subscription = "active" if info.trial_ends_at > now else "expired"
    ai_available = request.app.state.agent is not None
    offer = None if unlimited else report_offer(settings, ai_available)
    return {
        **await quota_rows(db, owner, now, unlimited=unlimited),
        "balance": int(balance or 0), "server_time": now, "payment_enabled": offer is not None,
        "ai_available": ai_available,
        "wechat_report_offer": offer,
        "polish_credits": await polish_credit_balance(db, owner, now),
        "trial": {
            "available": settings.benefit_trial_enabled and not unlimited, "status": subscription, "duration_days": TRIAL_DAYS,
            "started_at": info.trial_started_at if info else None, "expires_at": info.trial_ends_at if info else None,
            "free_limits": FREE_LIMITS, "trial_limits": TRIAL_LIMITS,
        },
        "checkin": {"available": settings.star_checkin_enabled, "completed": checked_in, "reward": CHECK_IN_COINS},
        "referral": {"available": settings.star_invite_enabled, "code": info.invite_code if info else None,
                     "reward": REFERRAL_COINS, "credited_count": invites},
    }


@router.get("")
async def current_benefits(request: Request, db: DbSession, account: Member) -> dict:
    return await overview(db, account, request, utc_now())


@router.post("/trial")
async def claim_trial(request: Request, db: DbSession, account: Member) -> dict:
    if has_unlimited_quota(account, request.app.state.settings):
        return await overview(db, account, request, utc_now())
    await lock_account(db, account.id)
    row = await plan_row(db, account.id)
    now = utc_now()
    if not row.trial_started_at:
        if not request.app.state.settings.benefit_trial_enabled:
            raise ApiError(409, "trial_inactive", "试用活动当前暂停领取。")
        row.trial_started_at = now
        row.trial_ends_at = now + timedelta(days=TRIAL_DAYS)
    await db.commit()
    return await overview(db, account, request, now)


@router.post("/check-in")
async def check_in(request: Request, db: DbSession, account: Member) -> dict:
    await lock_account(db, account.id)
    now = utc_now()
    day = str(window(now)[0])
    existing = await db.scalar(select(StarEntry.id).where(
        StarEntry.account_id == account.id, StarEntry.kind == "checkin", StarEntry.reference == day,
    ))
    if existing is None:
        if not request.app.state.settings.star_checkin_enabled:
            raise ApiError(409, "checkin_inactive", "签到活动当前暂停。")
        await post_stars(db, account.id, "checkin", day, CHECK_IN_COINS, now=now)
    await db.commit()
    return await overview(db, account, request, now)


@router.post("/invite-code")
async def issue_invite_code(request: Request, db: DbSession, account: Member) -> dict:
    if not request.app.state.settings.star_invite_enabled:
        raise ApiError(409, "invite_inactive", "邀请活动当前暂停。")
    await lock_account(db, account.id)
    row = await plan_row(db, account.id)
    if not row.invite_code:
        for _ in range(3):
            try:
                async with db.begin_nested():
                    row.invite_code = token_hex(6).upper()
                    await db.flush()
                break
            except IntegrityError:
                await db.refresh(row)
        else:
            raise ApiError(503, "invite_code_unavailable", "邀请码暂时无法生成，请稍后重试。")
    await db.commit()
    return await overview(db, account, request, utc_now())


@router.get("/usage")
async def usage_history(
    db: DbSession, account: Member, kind: QuotaKind | None = None,
    limit: Limit = 20, offset: Offset = 0,
) -> list[dict]:
    now = utc_now()
    query = select(QuotaEntry).where(QuotaEntry.account_id == account.id)
    if kind is not None:
        query = query.where(QuotaEntry.kind == kind)
    rows = (await db.scalars(
        query.order_by(QuotaEntry.updated_at.desc(), QuotaEntry.id.desc()).limit(limit).offset(offset)
    )).all()
    results = await usage_targets(
        db, account.id,
        [row.operation for row in rows if row.operation.startswith("turn:") or row.state == "consumed"],
    )
    return [{
        "id": row.id, "kind": row.kind, "day": row.day, "reason": QUOTA_REASONS[row.reason],
        "state": "released" if expired else row.state,
        "outcome_code": "expired" if expired else row.outcome,
        "outcome": QUOTA_OUTCOMES.get("expired" if expired else row.outcome, "未消耗额度" if row.outcome else None),
        "accepted_at": row.accepted_at, "updated_at": row.lease_until if expired else row.updated_at,
        "result": results.get(row.operation),
    } for row in rows for expired in [row.state == "reserved" and row.lease_until <= now]]


async def usage_targets(db: DbSession, owner: UUID, operations: list[str]) -> dict:
    turns, reports, polishes = [], [], []
    for operation in operations:
        kind, _, key = operation.partition(":")
        if kind == "report":
            reports.append(key)
        elif kind in ("turn", "polish"):
            try:
                identifier = UUID(key)
            except ValueError:
                continue
            (turns if kind == "turn" else polishes).append(identifier)
    linked = {}
    if turns:
        rows = await db.execute(select(Turn.id, Turn.conversation_id, Turn.client_message_id, Turn.question)
                                .join(Conversation, Turn.conversation_id == Conversation.id)
                                .where(Turn.id.in_(turns), Conversation.account_id == owner))
        for internal, conversation, message, question in rows:
            linked["turn:" + internal.hex] = {"view": "chat", "id": conversation, "message_id": message, "title": question[:100]}
    if reports or polishes:
        rows = await db.execute(select(ReadingReport.id, ReadingReport.request_key, ReadingReport.title)
                                .where(ReadingReport.account_id == owner, or_(
                                    ReadingReport.request_key.in_(reports), ReadingReport.id.in_(polishes),
                                )))
        for identifier, key, title in rows:
            target = {"view": "report", "id": identifier, "title": title}
            if key in reports:
                linked["report:" + key] = target
            if identifier in polishes:
                linked["polish:" + identifier.hex] = target
    return linked


@router.get("/stars")
async def star_history(db: DbSession, account: Member, limit: Limit = 20, offset: Offset = 0) -> list[dict]:
    rows = await db.scalars(select(StarEntry).where(StarEntry.account_id == account.id)
                            .order_by(StarEntry.created_at.desc(), StarEntry.id.desc()).limit(limit).offset(offset))
    return [{"id": row.id, "kind": row.kind, "reason": STAR_REASONS[row.kind], "delta": row.delta,
             "day": row.day, "created_at": row.created_at} for row in rows]
