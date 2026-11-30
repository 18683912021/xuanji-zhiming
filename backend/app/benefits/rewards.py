from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert

from app.accounts.models import Account
from app.benefits.models import BenefitAccount, StarEntry
from app.benefits.quota import window
from app.core.config import Settings
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError

CHECK_IN_COINS = 3
REFERRAL_COINS = 5
type InviteResult = Literal["credited", "inactive", "existing"]


async def post_stars(
    db: DbSession, owner: UUID, kind: str, reference: str, amount: int, *, now: datetime | None = None,
    invitee_id: UUID | None = None,
):
    now = now or utc_now()
    statement = insert(StarEntry).values(
        account_id=owner, kind=kind, reference=reference, delta=amount, day=window(now)[0], created_at=now,
        invitee_id=invitee_id,
    )
    await db.execute(statement.on_duplicate_key_update(id=StarEntry.id))


async def credit_inviter(
    db: DbSession, settings: Settings, invitee: Account, code: str | None,
) -> InviteResult | None:
    if code is None:
        return None
    if not settings.star_invite_enabled:
        return "inactive"
    row = await db.execute(select(BenefitAccount.account_id, Account).join(
        Account, Account.id == BenefitAccount.account_id,
    ).where(BenefitAccount.invite_code == code.upper()))
    match = row.one_or_none()
    if match is None or match[1].is_guest or (
        match[1].is_development_admin and not settings.development_admin_enabled
    ):
        raise ApiError(422, "invite_invalid", "邀请码不存在或已停用，请核对或清除后继续。")
    inviter = match[0]
    if inviter == invitee.id:
        raise ApiError(422, "invite_self", "不能使用自己的邀请码。")
    # The registration transaction alone may call this function for a new member.
    await post_stars(db, inviter, "referral", invitee.id.hex, REFERRAL_COINS, invitee_id=invitee.id)
    if await db.scalar(select(StarEntry.account_id).where(StarEntry.invitee_id == invitee.id)) != inviter:
        raise ApiError(409, "invite_already_recorded", "此账号已有邀请记录。")
    return "credited"
