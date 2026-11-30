from uuid import UUID

from sqlalchemy import case, or_, select, update
from sqlalchemy.orm import aliased

from app.community.access import pair_block
from app.community.match_models import MatchChoice, MatchConnection, MatchingPreference
from app.community.models import CommunityProfile
from app.core.db import DbSession, utc_now


async def mutual_peers(db: DbSession, viewer: UUID, peers: set[UUID]) -> set[UUID]:
    if not peers:
        return set()
    left_profile, right_profile = aliased(CommunityProfile), aliased(CommunityProfile)
    left_preference, right_preference = aliased(MatchingPreference), aliased(MatchingPreference)
    peer = case((MatchConnection.first_id == viewer, MatchConnection.second_id), else_=MatchConnection.first_id)
    rows = await db.scalars(select(peer).select_from(MatchConnection)
        .join(left_preference, left_preference.account_id == MatchConnection.first_id)
        .join(right_preference, right_preference.account_id == MatchConnection.second_id)
        .join(left_profile, left_profile.account_id == MatchConnection.first_id)
        .join(right_profile, right_profile.account_id == MatchConnection.second_id)
        .where(
            or_(MatchConnection.first_id == viewer, MatchConnection.second_id == viewer), peer.in_(peers),
            MatchConnection.status == "mutual",
            left_preference.enabled.is_(True), right_preference.enabled.is_(True),
            left_profile.enabled.is_(True), right_profile.enabled.is_(True),
            left_profile.suspended.is_(False), right_profile.suspended.is_(False),
            ~pair_block(viewer, peer),
        ))
    return set(rows)


async def revoke_pair(db: DbSession, first: UUID, second: UUID, *, clear_both: bool = False):
    left, right = sorted((first, second))
    now = utc_now()
    await db.execute(update(MatchConnection).where(
        MatchConnection.first_id == left, MatchConnection.second_id == right,
        MatchConnection.status == "mutual",
    ).values(status="withdrawn", updated_at=now))
    if clear_both:
        await db.execute(update(MatchChoice).where(MatchChoice.state == "liked", or_(
            (MatchChoice.actor_id == first) & (MatchChoice.target_id == second),
            (MatchChoice.actor_id == second) & (MatchChoice.target_id == first),
        )).values(state="withdrawn", updated_at=now))
