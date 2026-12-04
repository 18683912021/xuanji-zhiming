from uuid import UUID, uuid4

from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.mysql import insert

from app.accounts.models import Account
from app.community.match_access import revoke_pair
from app.community.models import CommunityProfile, CommunityRelation
from app.core.db import DbSession
from app.core.errors import ApiError


def pair_ids(first: UUID, second: UUID) -> tuple[UUID, UUID]:
    return (first, second) if first < second else (second, first)


async def lock_participants(db: DbSession, first: UUID, second: UUID) -> dict[UUID, Account]:
    if first == second:
        raise ApiError(422, "social_self", "请选择另一位用户。")
    participants = {}
    # Pair mutations always acquire the account locks before room or grant locks.
    for identifier in pair_ids(first, second):
        item = await db.get(Account, identifier, with_for_update=True, populate_existing=True)
        if item is None or item.is_guest:
            raise ApiError(404, "social_user_missing", "该用户暂不可联系。")
        participants[identifier] = item
    return participants


def either_direction(first: UUID, second: UUID):
    return or_(
        (CommunityRelation.actor_id == first) & (CommunityRelation.target_id == second),
        (CommunityRelation.actor_id == second) & (CommunityRelation.target_id == first),
    )


async def pair_blocked(db: DbSession, first: UUID, second: UUID, *, locked: bool = False) -> bool:
    query = select(CommunityRelation.actor_id).where(CommunityRelation.kind == "block", either_direction(first, second)).limit(1)
    return await db.scalar(query.with_for_update() if locked else query) is not None


async def pair_paused(db: DbSession, first: UUID, second: UUID, *, locked: bool = False) -> bool:
    query = select(CommunityProfile.account_id).where(
        CommunityProfile.account_id.in_((first, second)), CommunityProfile.suspended.is_(True),
    ).limit(1)
    return await db.scalar(query.with_for_update() if locked else query) is not None


async def block_target(db: DbSession, owner: UUID, identifier: UUID) -> UUID:
    mapped = await db.scalar(select(CommunityRelation.target_id).where(
        CommunityRelation.actor_id == owner, CommunityRelation.kind == "block", CommunityRelation.block_alias == identifier,
    ))
    return mapped or identifier


async def apply_block(db: DbSession, owner: UUID, peer: UUID, *, anonymous=False):
    stmt = insert(CommunityRelation).values(
        actor_id=owner, target_id=peer, kind="block", block_alias=uuid4() if anonymous else None,
    )
    await db.execute(stmt.on_duplicate_key_update(kind=CommunityRelation.kind))
    await db.execute(delete(CommunityRelation).where(CommunityRelation.kind == "follow", either_direction(owner, peer)))
    await revoke_pair(db, owner, peer, clear_both=True)


async def require_pair_available(db: DbSession, first: UUID, second: UUID) -> dict[UUID, Account]:
    """For new messages, invitations and other mutations addressed to a peer."""
    participants = await lock_participants(db, first, second)
    if await pair_blocked(db, first, second, locked=True) or await pair_paused(db, first, second, locked=True):
        raise ApiError(403, "social_pair_unavailable", "当前关系状态下无法向对方发送内容。")
    return participants
