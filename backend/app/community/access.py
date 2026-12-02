from uuid import UUID

from sqlalchemy import and_, exists, or_, select

from app.accounts.models import Account
from app.community.models import CommunityProfile, CommunityRelation
from app.community.schemas import ProfileCard
from app.core.db import DbSession
from app.core.errors import ApiError


def viewer_id(current) -> UUID | None:
    if current is not None and not current[1].is_guest:
        return current[1].id
    return None


def pair_block(viewer: UUID, target):
    return exists().where(CommunityRelation.kind == "block", or_(
        and_(CommunityRelation.actor_id == viewer, CommunityRelation.target_id == target),
        and_(CommunityRelation.actor_id == target, CommunityRelation.target_id == viewer),
    )).correlate_except(CommunityRelation)


def visible_profile(viewer: UUID | None):
    conditions = [CommunityProfile.enabled.is_(True), CommunityProfile.suspended.is_(False)]
    if viewer is not None:
        conditions.append(~pair_block(viewer, CommunityProfile.account_id))
    return and_(*conditions)


def profile_card(row: CommunityProfile, *, visible=True) -> ProfileCard:
    visible = visible and row.enabled and not row.suspended
    fields = ("nickname", "bio", "sign", "birthday", "personality", "gender")
    avatar = None
    if visible and row.settings.get("show_avatar"):
        avatar = row.avatar_record.reference() if row.avatar_record else row.settings.get("avatar", "star")
    return ProfileCard(id=row.account_id, avatar=avatar, **{
        field: row.settings.get(field) or None for field in fields
        if visible and row.settings.get("show_" + field)
    })


async def public_row(db: DbSession, subject: UUID, viewer: UUID | None) -> CommunityProfile:
    row = await db.scalar(select(CommunityProfile).where(
        CommunityProfile.account_id == subject, visible_profile(viewer),
    ))
    if row is None:
        raise ApiError(404, "community_profile_unavailable", "此主页当前不可访问。")
    return row


async def lock_accounts(db: DbSession, *ids: UUID) -> None:
    values = sorted(set(ids))
    rows = await db.scalars(select(Account.id).where(Account.id.in_(values)).order_by(Account.id).with_for_update())
    if len(rows.all()) != len(values):
        raise ApiError(404, "community_profile_unavailable", "此主页当前不可访问。")
