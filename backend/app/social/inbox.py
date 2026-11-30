from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.mysql import insert

from app.community.models import CommunityRelation
from app.core.db import DbSession, utc_now
from app.social.models import InboxEvent

type NoticeCategory = Literal["interaction", "invitation", "activity"]


async def put_notice(
    db: DbSession, owner_id: UUID, category: NoticeCategory, target_kind: str, target_id: UUID,
    title: str, summary: str, *, actor_id: UUID | None = None,
):
    identifier = uuid5(NAMESPACE_URL, f"xuanji-inbox/{owner_id}/{category}/{target_kind}/{target_id}/{actor_id}")
    statement = insert(InboxEvent).values(
        id=identifier, owner_id=owner_id, category=category, target_kind=target_kind,
        target_id=target_id, actor_id=actor_id, title=title, summary=summary, created_at=utc_now(),
    )
    changed = or_(InboxEvent.title != title, InboxEvent.summary != summary)
    await db.execute(statement.on_duplicate_key_update([
        ("read_at", case((changed, None), else_=InboxEvent.read_at)), ("title", title), ("summary", summary),
    ]))


async def remove_notice(
    db: DbSession, owner_id: UUID, target_kind: str, target_id: UUID, *, actor_id: UUID | None = None,
):
    query = delete(InboxEvent).where(
        InboxEvent.owner_id == owner_id, InboxEvent.target_kind == target_kind, InboxEvent.target_id == target_id,
    )
    if actor_id is not None:
        query = query.where(InboxEvent.actor_id == actor_id)
    await db.execute(query)


async def hidden_actors(db: DbSession, owner: UUID) -> set[UUID]:
    pairs = await db.execute(select(CommunityRelation.actor_id, CommunityRelation.target_id).where(
        CommunityRelation.kind == "block", or_(CommunityRelation.actor_id == owner, CommunityRelation.target_id == owner),
    ))
    return {right if left == owner else left for left, right in pairs}
