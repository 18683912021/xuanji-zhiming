from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import and_, exists, or_, select, update

from app.accounts.auth import Member
from app.community.access import lock_accounts, profile_card, public_row, visible_profile
from app.community.match_access import mutual_peers, revoke_pair
from app.community.match_models import MatchChoice, MatchConnection, MatchingPreference
from app.community.models import CommunityProfile
from app.community.schemas import ProfileCard, Sign
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.social.access import lock_participants, pair_ids

router = APIRouter(prefix="/matching", tags=["真人匹配"])
type Mode = Literal["discover", "birthday"]
type Limit = Annotated[int, Query(ge=1, le=40)]
type Offset = Annotated[int, Query(ge=0, le=10000)]


class PreferenceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool
    birthday_enabled: bool = False
    preferred_sign: Sign | None = None


class PreferenceOut(PreferenceInput):
    available: bool
    public_ready: bool
    birthday_ready: bool


class DecisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["like", "skip", "withdraw"]
    mode: Mode = "discover"


class MatchCard(BaseModel):
    profile: ProfileCard
    reason: str
    mutual: bool = False


def no_store(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


def require_matching(request: Request):
    if not request.app.state.settings.matching_available:
        raise ApiError(503, "matching_unavailable", "匹配当前暂停开放。")


def ready(profile: CommunityProfile | None) -> bool:
    return bool(profile and profile.enabled and not profile.suspended)


def shared_birthday(profile: CommunityProfile | None) -> str | None:
    if profile and profile.settings.get("show_birthday") and profile.settings.get("birthday") == profile.birthday:
        return profile.birthday
    return None


def preference_out(row, profile, available: bool) -> PreferenceOut:
    return PreferenceOut(available=available, public_ready=ready(profile),
                         birthday_ready=bool(ready(profile) and shared_birthday(profile)),
                         enabled=bool(row and row.enabled), birthday_enabled=bool(row and row.birthday_enabled),
                         preferred_sign=row.preferred_sign if row else None)


@router.get("/status")
def matching_status(request: Request, response: Response) -> dict[str, bool]:
    response.headers["Cache-Control"] = "no-store"
    return {"available": request.app.state.settings.matching_available}


@router.get("/preferences")
async def preferences(request: Request, response: Response, db: DbSession, account: Member) -> PreferenceOut:
    no_store(response)
    return preference_out(await db.get(MatchingPreference, account.id), await db.get(CommunityProfile, account.id),
                          request.app.state.settings.matching_available)


@router.put("/preferences")
async def save_preferences(payload: PreferenceInput, request: Request, db: DbSession, account: Member) -> PreferenceOut:
    if payload.enabled:
        require_matching(request)
    await lock_accounts(db, account.id)
    profile = await db.get(CommunityProfile, account.id)
    if payload.enabled and not ready(profile):
        raise ApiError(409, "matching_profile_required", "先开放个人主页，再选择参与匹配。")
    if payload.enabled and payload.birthday_enabled and not shared_birthday(profile):
        raise ApiError(422, "matching_birthday_required", "先选择公开生日月日，再参加同生日匹配。")
    row = await db.get(MatchingPreference, account.id, with_for_update=True)
    if row is None and payload.enabled:
        row = MatchingPreference(account_id=account.id)
        db.add(row)
    if row is not None:
        row.enabled, row.birthday_enabled, row.preferred_sign = payload.enabled, payload.birthday_enabled, payload.preferred_sign
        row.updated_at = utc_now()
    result = preference_out(row, profile, request.app.state.settings.matching_available)
    await db.commit()
    return result


@router.delete("/preferences")
async def leave_matching(request: Request, response: Response, db: DbSession, account: Member) -> PreferenceOut:
    no_store(response)
    await lock_accounts(db, account.id)
    preference = await db.get(MatchingPreference, account.id, with_for_update=True)
    if preference is not None:
        now = utc_now()
        preference.enabled, preference.birthday_enabled, preference.preferred_sign = False, False, None
        preference.updated_at = now
        await db.execute(update(MatchConnection).where(
            or_(MatchConnection.first_id == account.id, MatchConnection.second_id == account.id),
            MatchConnection.status == "mutual",
        ).values(status="withdrawn", updated_at=now))
        await db.execute(update(MatchChoice).where(or_(
            and_(MatchChoice.actor_id == account.id, MatchChoice.state != "withdrawn"),
            and_(MatchChoice.target_id == account.id, MatchChoice.state == "liked"),
        )).values(state="withdrawn", updated_at=now))
    result = preference_out(preference, await db.get(CommunityProfile, account.id), request.app.state.settings.matching_available)
    await db.commit()
    return result


async def discovery_context(db: DbSession, owner: UUID, mode: Mode):
    profile = await public_row(db, owner, owner)
    preference = await db.get(MatchingPreference, owner)
    if not preference or not preference.enabled:
        raise ApiError(409, "matching_opt_in_required", "开启参与后可以浏览候选。")
    if mode == "birthday" and not (preference.birthday_enabled and shared_birthday(profile)):
        raise ApiError(409, "matching_birthday_required", "公开生日月日并开启同生日匹配后可以查看候选。")
    return profile, preference


def candidate_query(owner: UUID, mode: Mode, profile, preference):
    query = select(CommunityProfile).join(MatchingPreference, MatchingPreference.account_id == CommunityProfile.account_id)
    query = query.where(CommunityProfile.account_id != owner, visible_profile(owner), MatchingPreference.enabled.is_(True))
    if mode == "birthday":
        query = query.where(
            MatchingPreference.birthday_enabled.is_(True), CommunityProfile.birthday == profile.birthday,
            CommunityProfile.settings["show_birthday"].as_boolean().is_(True),
            CommunityProfile.settings["birthday"].as_string() == profile.birthday,
        )
    elif preference.preferred_sign:
        query = query.where(CommunityProfile.sign == preference.preferred_sign)
    return query


def unchosen(owner: UUID):
    return ~exists().where(
        MatchChoice.actor_id == owner, MatchChoice.target_id == CommunityProfile.account_id,
        MatchChoice.state.in_(("liked", "skipped")),
    )


@router.get("/candidates/{target}", response_model_exclude_none=True)
async def open_candidate(target: UUID, request: Request, response: Response, db: DbSession, account: Member,
                         mode: Mode = "discover", saved: bool = False) -> MatchCard:
    no_store(response)
    require_matching(request)
    profile, preference = await discovery_context(db, account.id, mode if not saved else "discover")
    if saved:
        query = select(CommunityProfile).join(
            MatchingPreference, MatchingPreference.account_id == CommunityProfile.account_id,
        ).where(visible_profile(account.id), MatchingPreference.enabled.is_(True), exists().where(
            MatchChoice.actor_id == account.id, MatchChoice.target_id == CommunityProfile.account_id,
            MatchChoice.state == "liked",
        ))
    else:
        query = candidate_query(account.id, mode, profile, preference).where(unchosen(account.id))
    row = await db.scalar(query.where(CommunityProfile.account_id == target))
    if not row:
        raise ApiError(404, "matching_candidate_unavailable", "这位候选当前不可见，请刷新候选列表。")
    mutual = saved and target in await mutual_peers(db, account.id, {target})
    return MatchCard(profile=profile_card(row), mutual=mutual,
                     reason="双方已互相喜欢" if mutual else "对方已主动选择参与匹配")


@router.get("/candidates", response_model_exclude_none=True)
async def candidates(request: Request, response: Response, db: DbSession, account: Member,
                     mode: Mode = "discover", limit: Limit = 20, offset: Offset = 0, anchor: UUID | None = None) -> list[MatchCard]:
    no_store(response)
    require_matching(request)
    profile, preference = await discovery_context(db, account.id, mode)
    query = candidate_query(account.id, mode, profile, preference).where(unchosen(account.id))
    origin = await db.scalar(query.where(CommunityProfile.account_id == anchor)) if anchor else None
    if origin:
        query = query.where(or_(CommunityProfile.updated_at < origin.updated_at, and_(
            CommunityProfile.updated_at == origin.updated_at, CommunityProfile.account_id <= origin.account_id,
        )))
    rows = await db.scalars(query.order_by(CommunityProfile.updated_at.desc(), CommunityProfile.account_id.desc()).limit(limit).offset(offset))
    reason = "公开生日月日相同" if mode == "birthday" else (
        "符合你选择的星座偏好" if preference.preferred_sign else "对方也已主动选择参与匹配"
    )
    return [MatchCard(profile=profile_card(row), reason=reason) for row in rows]


@router.get("/choices", response_model_exclude_none=True)
async def choices(request: Request, response: Response, db: DbSession, account: Member,
                  limit: Limit = 20, offset: Offset = 0, anchor: UUID | None = None) -> list[MatchCard]:
    no_store(response)
    require_matching(request)
    if not ready(await db.get(CommunityProfile, account.id)):
        return []
    query = select(CommunityProfile, MatchChoice.updated_at).join(
        MatchChoice, MatchChoice.target_id == CommunityProfile.account_id,
    ).join(MatchingPreference, MatchingPreference.account_id == CommunityProfile.account_id).where(
        MatchChoice.actor_id == account.id, MatchChoice.state == "liked", visible_profile(account.id),
        MatchingPreference.enabled.is_(True),
    )
    origin = (await db.execute(query.where(CommunityProfile.account_id == anchor))).one_or_none() if anchor else None
    if origin:
        profile, updated = origin
        query = query.where(or_(MatchChoice.updated_at < updated, and_(
            MatchChoice.updated_at == updated, CommunityProfile.account_id >= profile.account_id,
        )))
    rows = (await db.scalars(query.order_by(MatchChoice.updated_at.desc(), CommunityProfile.account_id).limit(limit).offset(offset))).all()
    mutual = await mutual_peers(db, account.id, {row.account_id for row in rows})
    return [MatchCard(profile=profile_card(row), mutual=row.account_id in mutual,
                      reason="双方已互相喜欢" if row.account_id in mutual else "已送出喜欢") for row in rows]


@router.put("/choices/{target}")
async def decide(target: UUID, payload: DecisionInput, request: Request, db: DbSession, account: Member) -> dict:
    if payload.action != "withdraw":
        require_matching(request)
    await lock_participants(db, account.id, target)
    item = await db.get(MatchChoice, (account.id, target), with_for_update=True)
    if payload.action == "withdraw":
        if item and item.state != "withdrawn":
            item.state, item.updated_at = "withdrawn", utc_now()
            await revoke_pair(db, account.id, target)
        await db.commit()
        return {"state": "withdrawn", "mutual": False}

    profile, preference = await discovery_context(db, account.id, payload.mode)
    eligible = await db.scalar(candidate_query(account.id, payload.mode, profile, preference).where(
        CommunityProfile.account_id == target,
    ))
    if not eligible:
        raise ApiError(404, "matching_candidate_unavailable", "这位候选当前不可见，请刷新后继续。")
    if item and item.state == "liked" and payload.action == "skip":
        raise ApiError(409, "matching_choice_conflict", "已喜欢这位用户，可先在我的心动中撤回。")
    state = "liked" if payload.action == "like" else "skipped"
    if item is None:
        item = MatchChoice(actor_id=account.id, target_id=target, state=state, mode=payload.mode)
        db.add(item)
    elif item.state != state:
        item.state, item.mode, item.updated_at = state, payload.mode, utc_now()
    reciprocal = await db.get(MatchChoice, (target, account.id))
    mutual = state == "liked" and reciprocal is not None and reciprocal.state == "liked"
    if mutual:
        first, second = pair_ids(account.id, target)
        link = await db.get(MatchConnection, (first, second), with_for_update=True)
        if not link:
            db.add(MatchConnection(first_id=first, second_id=second, status="mutual"))
        elif link.status != "mutual":
            link.status, link.confirmed_at, link.updated_at = "mutual", utc_now(), utc_now()
    await db.commit()
    return {"state": state, "mutual": mutual}
