from datetime import datetime, time, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, or_, select, update

from app.accounts.auth import DEVELOPMENT_ADMIN_USERNAME, is_administrator
from app.accounts.models import Account
from app.benefits.models import BenefitAccount, QuotaEntry
from app.core.config import Settings
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.payments.models import VirtualPaymentOrder

type QuotaKind = Literal["ai", "report", "deep"]
type QuotaStatus = Literal["available", "all_reserved", "exhausted"]
ZONE = ZoneInfo("Asia/Shanghai")
DEEP_LIMIT = 5
FREE_LIMITS = {"ai": 8, "report": 3, "deep": DEEP_LIMIT}
TRIAL_LIMITS = {"ai": 12, "report": 5, "deep": DEEP_LIMIT}
QUOTA_LABELS = {"ai": "对话", "report": "报告", "deep": "深度解读"}
TRIAL_DAYS = 7
PAID_REPORT_POLISH = "report_polish_paid"


def window(now: datetime):
    day = now.astimezone(ZONE).date()
    reset = datetime.combine(day + timedelta(days=1), time.min, ZONE)
    return day, reset


async def lock_account(db: DbSession, owner: UUID) -> None:
    if await db.scalar(select(Account.id).where(Account.id == owner).with_for_update()) is None:
        raise ApiError(401, "session_expired", "会话已失效，请重新登录。")


def has_unlimited_quota(account: Account, settings: Settings) -> bool:
    return account.username == DEVELOPMENT_ADMIN_USERNAME and (
        is_administrator(account, settings)
        or (settings.environment in ("test", "testing", "staging")
            and account.id == settings.production_admin_account_id)
    )


def limits(account: BenefitAccount | None, now: datetime) -> dict[str, int]:
    return TRIAL_LIMITS if account and account.trial_ends_at and account.trial_ends_at > now else FREE_LIMITS


def quota_status(limit: int, used: int, pending: int) -> QuotaStatus:
    if used >= limit:
        return "exhausted"
    if used + pending >= limit:
        return "all_reserved"
    return "available"


async def quota_rows(db: DbSession, owner: UUID, now: datetime, *, unlimited: bool = False) -> dict:
    day, reset = window(now)
    plan = await db.get(BenefitAccount, owner)
    rows = await db.execute(select(QuotaEntry.kind, QuotaEntry.state, func.count()).where(
        QuotaEntry.account_id == owner, QuotaEntry.day == day,
        QuotaEntry.reason != PAID_REPORT_POLISH,
        or_(QuotaEntry.state == "consumed", and_(QuotaEntry.state == "reserved", QuotaEntry.lease_until > now)),
    ).group_by(QuotaEntry.kind, QuotaEntry.state))
    counts = {(kind, state): total for kind, state, total in rows}
    quotas = {}
    states = {}
    for kind, limit in limits(plan, now).items():
        used = counts.get((kind, "consumed"), 0)
        pending = counts.get((kind, "reserved"), 0)
        quotas[kind] = {"limit": 0 if unlimited else limit, "used": used, "pending": pending,
                        "remaining": 0 if unlimited else max(0, limit - used - pending)}
        states[kind] = "available" if unlimited else quota_status(limit, used, pending)
    return {"day": day, "reset_at": reset, "timezone": ZONE.key, "unlimited": unlimited,
            "quotas": quotas, "quota_states": states}


async def entry_for(db: DbSession, owner: UUID, kind: QuotaKind, operation: str) -> QuotaEntry | None:
    return await db.scalar(select(QuotaEntry).where(
        QuotaEntry.account_id == owner, QuotaEntry.kind == kind, QuotaEntry.operation == operation,
    ))


def available_polish_credits(owner: UUID, now: datetime):
    return select(VirtualPaymentOrder).outerjoin(
        QuotaEntry, QuotaEntry.id == VirtualPaymentOrder.credit_entry_id,
    ).where(
        VirtualPaymentOrder.account_id == owner,
        VirtualPaymentOrder.state == "delivered",
        or_(
            VirtualPaymentOrder.credit_entry_id.is_(None),
            QuotaEntry.state == "released",
            and_(QuotaEntry.state == "reserved", QuotaEntry.lease_until <= now),
        ),
    )


async def polish_credit_balance(db: DbSession, owner: UUID, now: datetime) -> int:
    available = available_polish_credits(owner, now).with_only_columns(VirtualPaymentOrder.number)
    return int(await db.scalar(select(func.count()).select_from(available.subquery())) or 0)


async def reserve(
    db: DbSession, owner: UUID, kind: QuotaKind, operation: str, reason: str,
    attempt: UUID, lease_until: datetime, *, now: datetime, unlimited: bool = False,
) -> QuotaEntry:
    """Mutate under the account lock. A held slot prevents overlapping successes."""
    row = await entry_for(db, owner, kind, operation)
    if row and row.state == "consumed":
        raise ApiError(410, "quota_already_delivered", "这次请求已交付。可回看原结果，或发起一次新请求。")
    if row and row.state == "reserved" and row.lease_until > now:
        raise ApiError(409, "quota_in_progress", "该请求正在处理，请稍后查看或沿用原编号重试。")
    day, reset_at = window(now)
    state = "available" if unlimited else (await quota_rows(db, owner, now))["quota_states"][kind]
    credit = None
    if state == "exhausted" and reason == "report_polish":
        credit = await db.scalar(available_polish_credits(owner, now).order_by(
            VirtualPaymentOrder.created_at, VirtualPaymentOrder.number,
        ).limit(1).with_for_update())
    if state != "available" and credit is None:
        label = QUOTA_LABELS[kind]
        if state == "all_reserved":
            raise ApiError(429, "quota_all_reserved", f"{label}的剩余次数正在处理其他请求，完成或失败后可刷新核对。")
        reset = reset_at.strftime("%m月%d日 %H:%M")
        raise ApiError(429, "quota_exhausted", f"今日{label}额度已用完，北京时间{reset}恢复。")
    if row is None:
        row = QuotaEntry(account_id=owner, kind=kind, operation=operation)
        db.add(row)
    elif row.reason == PAID_REPORT_POLISH:
        await db.execute(update(VirtualPaymentOrder).where(
            VirtualPaymentOrder.credit_entry_id == row.id,
        ).values(credit_entry_id=None))
    row.day = day
    row.reason = PAID_REPORT_POLISH if credit is not None else reason
    row.state = "reserved"
    row.outcome = None
    row.attempt_id = attempt
    row.lease_until = lease_until
    row.accepted_at = row.updated_at = now
    if credit is not None:
        await db.flush()
        credit.credit_entry_id = row.id
    return row


async def settle(
    db: DbSession, owner: UUID, kind: QuotaKind, operation: str, attempt: UUID,
    *, delivered: bool, outcome: str | None = None, now: datetime | None = None,
) -> bool:
    """Settle the matching attempt inside the transaction that records its result."""
    current = now or utc_now()
    row = await entry_for(db, owner, kind, operation)
    if row is None or row.attempt_id != attempt or row.state != "reserved":
        return False
    accepted = delivered and row.lease_until > current
    release_reason = "expired" if delivered else outcome
    if accepted and row.reason == PAID_REPORT_POLISH:
        credit = await db.scalar(select(VirtualPaymentOrder).where(
            VirtualPaymentOrder.credit_entry_id == row.id,
        ).with_for_update())
        if credit is None or credit.state != "delivered":
            accepted, release_reason = False, "report_credit_refunded"
    row.state = "consumed" if accepted else "released"
    row.outcome = None if accepted else release_reason
    row.updated_at = current
    return accepted
