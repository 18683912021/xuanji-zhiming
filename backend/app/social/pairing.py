from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256
from json import dumps
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import and_, case, or_, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.orm import aliased
from starlette.concurrency import run_in_threadpool

from app.accounts.auth import Member
from app.accounts.models import Account, BirthProfile
from app.community.access import pair_block
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.readings.bazi import (
    BAZI_VERSION,
    PAIR_RULES,
    PILLAR_LABELS,
    BirthInput,
    build_bazi,
    compare_pillars,
)
from app.readings.router import RequestKey
from app.social.access import lock_participants, require_pair_available
from app.social.inbox import put_notice
from app.social.pairing_models import PairAcceptance, PairInvitation, PairSnapshot, PairSummary

router = APIRouter(prefix="/pair-invitations", tags=["合盘邀请"])

type Scope = Literal["summary", "details"]
type Status = Literal["pending", "expired", "declined", "withdrawn", "accepted", "revoked"]
type Direction = Literal["sent", "received"]
type Revision = Annotated[int, Field(ge=1)]


class ProfileChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_id: UUID


class InvitationCreate(ProfileChoice):
    username: (
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True, to_lower=True, pattern=r"^[A-Za-z][A-Za-z0-9_]{2,23}$"
            ),
        ]
        | None
    ) = None
    recipient_id: UUID | None = None
    purpose: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=220)]
    scope: Scope = "summary"
    public_link: bool = False

    @model_validator(mode="after")
    def one_recipient(self):
        if (self.username is None) == (self.recipient_id is None):
            raise ValueError("请选择一个邀请对象。")
        return self


class ProfileUpdate(ProfileChoice):
    revision: Revision


class Consent(ProfileUpdate):
    scope: Scope
    public_link: bool = False


class InvitationOut(BaseModel):
    id: UUID
    direction: Direction
    sender: str
    recipient: str
    purpose: str
    scope: Scope
    public_link: bool
    status: Status
    sender_profile_id: UUID | None
    revision: int
    created_at: datetime
    expires_at: datetime


class RelationCount(BaseModel):
    name: str
    count: int


class RelationDetail(BaseModel):
    type: str
    left: str
    right: str
    pair: str


class PublicSummary(BaseModel):
    version: str
    counts: list[RelationCount]


class PairCoverage(BaseModel):
    sender: list[str]
    recipient: list[str]


class PairObservation(BaseModel):
    rule: str | None
    situation: str
    question: str


class ResultOut(PublicSummary):
    invitation: InvitationOut
    accepted_at: datetime
    scope: Scope
    details: list[RelationDetail] | None
    share_token: UUID | None
    coverage: PairCoverage | None = None
    observation: PairObservation


OBSERVATIONS = {
    "地支六冲": ("计划临时变化时，可以先弄清双方各自最难调整的一步。", "这次安排里，有哪一步你希望先确定？"),
    "地支六害": ("收到一句没说清的提醒时，双方可以先核对各自理解的意思。", "你希望我这次先确认什么？"),
    "地支六合": ("准备一起做一件事时，可以从双方已经同意的安排开始。", "我们都同意先做哪一步？"),
    "天干五合": ("一起分工时，可以看看两个人分别愿意接哪些事。", "你想负责哪一步，需要我配合什么？"),
}


def observation(counts: list[dict]) -> PairObservation:
    present = {row["name"] for row in counts if row["count"]}
    for rule, (situation, question) in OBSERVATIONS.items():
        if rule in present:
            return PairObservation(rule=rule, situation=situation, question=question)
    return PairObservation(rule=None, situation="已确认的柱位里暂无可引用的合冲组合，可以从一次真实的共同安排聊起。",
                           question="下一次一起安排时，你希望提前多久商量？")


def digest(data: dict) -> str:
    return sha256(dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def chart_input(profile: BirthProfile) -> dict:
    birth = BirthInput.from_saved(profile.birth)
    precision = (profile.details or {}).get("time_precision")
    if precision is None:
        precision = "minute" if birth.birth_time and birth.birth_time.second == 0 else "second"
    return {"birth": birth.model_dump(mode="json"), "minute_precision": precision == "minute"}


def calculate(first: dict, second: dict) -> tuple[list[dict], list[dict], dict]:
    first_chart = build_bazi(
        BirthInput.from_saved(first["birth"]), minute_precision=first["minute_precision"]
    )
    second_chart = build_bazi(
        BirthInput.from_saved(second["birth"]), minute_precision=second["minute_precision"]
    )
    relations = compare_pillars(first_chart, second_chart)
    totals = Counter(item["type"] for item in relations)
    coverage = {side: [PILLAR_LABELS[key] for key, pillar in chart["pillars"].items() if pillar]
                for side, chart in (("sender", first_chart), ("recipient", second_chart))}
    return relations, [{"name": name, "count": totals[name]} for name, _, _ in PAIR_RULES], coverage


def status_of(invitation: PairInvitation) -> Status:
    if invitation.status == "pending" and invitation.expires_at <= utc_now():
        return "expired"
    return invitation.status


def invitation_out(
    invitation: PairInvitation, actor: UUID, sender: str, recipient: str
) -> InvitationOut:
    sent = invitation.sender_id == actor
    state = status_of(invitation)
    return InvitationOut(
        id=invitation.id,
        direction="sent" if sent else "received",
        sender=sender,
        recipient=recipient,
        purpose=invitation.purpose,
        scope=invitation.offered_scope,
        public_link=invitation.offered_link,
        status=state,
        sender_profile_id=invitation.sender_profile_id if sent and state == "pending" else None,
        revision=invitation.revision,
        created_at=invitation.created_at,
        expires_at=invitation.expires_at,
    )


def participants():
    sender = aliased(Account)
    recipient = aliased(Account)
    return (
        select(PairInvitation, sender.display_name, recipient.display_name)
        .join(sender, sender.id == PairInvitation.sender_id)
        .join(recipient, recipient.id == PairInvitation.recipient_id)
    )


def unavailable() -> ApiError:
    return ApiError(
        404, "pair_invitation_unavailable", "这份合盘邀请当前不可访问。请返回邀请列表。"
    )


async def participant(
    db: DbSession, invitation_id: UUID, actor: UUID, *, lock=False, allow_blocked=False
):
    query = participants().where(
        PairInvitation.id == invitation_id,
        or_(PairInvitation.sender_id == actor, PairInvitation.recipient_id == actor),
    )
    if lock:
        pair = (
            await db.execute(
                query.with_only_columns(PairInvitation.sender_id, PairInvitation.recipient_id)
            )
        ).one_or_none()
        if pair is None:
            raise unavailable()
        await (lock_participants if allow_blocked else require_pair_available)(db, *pair)
        query = query.with_for_update(of=PairInvitation)
    if not allow_blocked:
        query = query.where(~pair_block(PairInvitation.sender_id, PairInvitation.recipient_id))
    row = (await db.execute(query)).one_or_none()
    if row is None:
        raise unavailable()
    return row._tuple()


def require_party(actor: UUID, allowed: UUID) -> None:
    if actor != allowed:
        raise ApiError(403, "pair_invitation_role", "本次操作需要由邀请中的指定一方完成。")


def require_pending(invitation: PairInvitation, revision: int | None = None) -> None:
    state = status_of(invitation)
    if state == "expired":
        raise ApiError(409, "pair_invitation_expired", "邀请已过期，请重新发起邀请。")
    if state != "pending":
        raise ApiError(409, "pair_invitation_closed", "这份邀请已结束，请刷新查看状态。")
    if revision is not None and revision != invitation.revision:
        raise ApiError(409, "pair_invitation_changed", "邀请方已更新档案，请刷新后重新确认。")


def clear_pending_profile(invitation: PairInvitation) -> None:
    invitation.sender_profile_id = None
    invitation.profile_hash = None


async def notice(db: DbSession, invitation: PairInvitation, owner: UUID, summary: str) -> None:
    actor = invitation.sender_id if owner == invitation.recipient_id else invitation.recipient_id
    await put_notice(
        db,
        owner,
        "invitation",
        "pair-invitation",
        invitation.id,
        "合盘邀请",
        summary,
        actor_id=actor,
    )


async def own_profile(db: DbSession, owner: UUID, profile_id: UUID) -> BirthProfile:
    profile = await db.scalar(
        select(BirthProfile).where(
            BirthProfile.id == profile_id,
            BirthProfile.account_id == owner,
        )
    )
    if profile is None:
        raise ApiError(404, "pair_profile_unavailable", "请选择自己账号中的有效出生档案。")
    return profile


@router.get("")
async def list_invitations(
    db: DbSession,
    account: Member,
    response: Response,
    direction: Literal["all", "sent", "received"] = "all",
    status: Status | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    anchor: UUID | None = None,
) -> list[InvitationOut]:
    response.headers["Cache-Control"] = "private, no-store"
    sent = PairInvitation.sender_id == account.id
    received = PairInvitation.recipient_id == account.id
    now = utc_now()
    pending = (PairInvitation.status == "pending") & (PairInvitation.expires_at > now)
    query = (
        participants()
        .where(
            {"all": or_(sent, received), "sent": sent, "received": received}[direction],
            ~pair_block(PairInvitation.sender_id, PairInvitation.recipient_id),
        )
    )
    if status == "pending":
        query = query.where(pending)
    elif status == "expired":
        query = query.where(PairInvitation.status == "pending", PairInvitation.expires_at <= now)
    elif status is not None:
        query = query.where(PairInvitation.status == status)
    priority = case((pending, 1), else_=0)
    origin = await db.scalar(query.where(PairInvitation.id == anchor)) if anchor else None
    if origin:
        rank = 1 if origin.status == "pending" and origin.expires_at > now else 0
        query = query.where(or_(priority < rank, and_(priority == rank, or_(
            PairInvitation.created_at < origin.created_at, and_(
                PairInvitation.created_at == origin.created_at, PairInvitation.id <= origin.id,
            ),
        ))))
    rows = await db.execute(query.order_by(priority.desc(), PairInvitation.created_at.desc(), PairInvitation.id.desc())
                            .offset(offset).limit(limit))
    return [invitation_out(row, account.id, sender, recipient) for row, sender, recipient in rows]


@router.post("")
async def create_invitation(
    payload: InvitationCreate, key: RequestKey, db: DbSession, account: Member
) -> InvitationOut:
    creation_hash = digest(payload.model_dump(mode="json"))
    same_key = (PairInvitation.sender_id == account.id, PairInvitation.create_key == key)
    prior = await db.scalar(select(PairInvitation).where(*same_key))
    if prior is None:
        target = (
            Account.id == payload.recipient_id
            if payload.recipient_id
            else Account.username == payload.username
        )
        recipient = await db.scalar(
            select(Account).where(target, ~pair_block(account.id, Account.id))
        )
        if recipient is None or recipient.is_guest:
            raise ApiError(
                404, "pair_recipient_unavailable", "邀请对象当前不可用，请核对对方的账号名。"
            )
        if recipient.id == account.id:
            raise ApiError(422, "pair_recipient_self", "请邀请另一位成员账号。")
    else:
        recipient = await db.get(Account, prior.recipient_id)
    await require_pair_available(db, account.id, recipient.id)
    proposed_id = uuid4()
    if prior is None:
        profile = await own_profile(db, account.id, payload.profile_id)
        now = utc_now()
        statement = insert(PairInvitation).values(
            id=proposed_id,
            sender_id=account.id,
            recipient_id=recipient.id,
            sender_profile_id=profile.id,
            profile_hash=digest(chart_input(profile)),
            create_key=key,
            creation_hash=creation_hash,
            purpose=payload.purpose,
            offered_scope=payload.scope,
            offered_link=payload.public_link,
            revision=1,
            status="pending",
            created_at=now,
            expires_at=now + timedelta(days=7),
        )
        await db.execute(statement.on_duplicate_key_update(id=PairInvitation.id))
    row = (
        await db.execute(participants().where(*same_key).with_for_update(of=PairInvitation))
    ).one()
    invitation, sender, recipient_name = row
    if invitation.creation_hash != creation_hash:
        raise ApiError(
            409, "pair_invitation_request_conflict", "这次提交已用于另一份邀请。请重新提交。"
        )
    if invitation.id == proposed_id:
        await notice(
            db, invitation, invitation.recipient_id, "收到合盘邀请，请确认档案和共享范围。"
        )
    await db.commit()
    return invitation_out(invitation, account.id, sender, recipient_name)


@router.get("/shared/{token}")
async def public_summary(token: UUID, db: DbSession, response: Response) -> PublicSummary:
    response.headers["Cache-Control"] = "no-store"
    summary = (
        await db.execute(
            select(PairSnapshot.version, PairSummary.counts)
            .join(PairSummary, PairSummary.invitation_id == PairSnapshot.invitation_id)
            .join(PairInvitation, PairInvitation.id == PairSnapshot.invitation_id)
            .where(
                PairSummary.token == token,
                PairInvitation.status == "accepted",
                ~pair_block(PairInvitation.sender_id, PairInvitation.recipient_id),
            )
        )
    ).one_or_none()
    if summary is None:
        raise ApiError(404, "pair_share_unavailable", "这份共享摘要当前不可访问。")
    return PublicSummary(version=summary.version, counts=summary.counts)


@router.get("/{invitation_id}")
async def get_invitation(invitation_id: UUID, db: DbSession, account: Member, response: Response) -> InvitationOut:
    response.headers["Cache-Control"] = "private, no-store"
    invitation, sender, recipient = await participant(db, invitation_id, account.id)
    return invitation_out(invitation, account.id, sender, recipient)


@router.put("/{invitation_id}/profile")
async def replace_profile(
    invitation_id: UUID, payload: ProfileUpdate, db: DbSession, account: Member
) -> InvitationOut:
    invitation, sender, recipient = await participant(db, invitation_id, account.id, lock=True)
    require_party(account.id, invitation.sender_id)
    require_pending(invitation, payload.revision)
    profile = await own_profile(db, account.id, payload.profile_id)
    profile_hash = digest(chart_input(profile))
    if (invitation.sender_profile_id, invitation.profile_hash) != (profile.id, profile_hash):
        invitation.sender_profile_id = profile.id
        invitation.profile_hash = profile_hash
        invitation.revision += 1
    await db.commit()
    return invitation_out(invitation, account.id, sender, recipient)


@router.post("/{invitation_id}/accept")
async def accept(
    invitation_id: UUID, payload: Consent, db: DbSession, account: Member
) -> InvitationOut:
    invitation, sender, recipient = await participant(db, invitation_id, account.id, lock=True)
    require_party(account.id, invitation.recipient_id)
    request_hash = digest(payload.model_dump(mode="json"))
    if invitation.status == "accepted":
        event = await db.scalar(
            select(PairAcceptance)
            .where(PairAcceptance.invitation_id == invitation.id)
            .with_for_update()
        )
        if event.request_hash == request_hash:
            return invitation_out(invitation, account.id, sender, recipient)
        raise ApiError(409, "pair_acceptance_conflict", "已确认过共享范围，请查看原结果。")
    require_pending(invitation, payload.revision)
    if (payload.scope == "details" and invitation.offered_scope == "summary") or (
        payload.public_link and not invitation.offered_link
    ):
        raise ApiError(422, "pair_scope_unavailable", "共享范围超过邀请方提供的授权。")

    profiles = {
        profile.id: profile
        for profile in await db.scalars(
            select(BirthProfile)
            .where(
                BirthProfile.id.in_([invitation.sender_profile_id, payload.profile_id]),
            )
            .order_by(BirthProfile.id)
            .with_for_update()
        )
    }
    second = profiles.get(payload.profile_id)
    if second is None or second.account_id != account.id:
        raise ApiError(404, "pair_profile_unavailable", "请选择自己账号中的有效出生档案。")
    first = profiles.get(invitation.sender_profile_id)
    if first is None or first.account_id != invitation.sender_id:
        raise ApiError(
            409, "pair_sender_profile_changed", "邀请方的档案已变更，请对方在邀请中更新档案。"
        )
    first_input = chart_input(first)
    if digest(first_input) != invitation.profile_hash:
        raise ApiError(
            409, "pair_sender_profile_changed", "邀请方的档案已变更，请对方在邀请中更新档案。"
        )

    relations, counts, coverage = await run_in_threadpool(calculate, first_input, chart_input(second))
    require_pending(invitation)
    db.add(
        PairAcceptance(
            invitation_id=invitation.id,
            request_hash=request_hash,
            scope=payload.scope,
            public_link=payload.public_link,
        )
    )
    await db.flush()
    db.add(
        PairSnapshot(
            invitation_id=invitation.id,
            version=BAZI_VERSION,
            calculation={
                "relations": relations if payload.scope == "details" else [],
                "coverage": coverage if payload.scope == "details" else None,
            },
        )
    )
    await db.flush()
    db.add(
        PairSummary(
            invitation_id=invitation.id,
            token=uuid4() if payload.public_link else None,
            counts=counts,
        )
    )
    invitation.status = "accepted"
    clear_pending_profile(invitation)
    await notice(db, invitation, invitation.sender_id, "双方已确认共享范围，可以查看合盘结果。")
    await notice(db, invitation, invitation.recipient_id, "双方已确认共享范围，可以查看合盘结果。")
    await db.commit()
    return invitation_out(invitation, account.id, sender, recipient)


@router.post("/{invitation_id}/decline")
async def decline(invitation_id: UUID, db: DbSession, account: Member) -> InvitationOut:
    invitation, sender, recipient = await participant(db, invitation_id, account.id, lock=True)
    require_party(account.id, invitation.recipient_id)
    if invitation.status != "declined":
        require_pending(invitation)
        invitation.status = "declined"
        clear_pending_profile(invitation)
        await notice(db, invitation, invitation.sender_id, "这份邀请已被拒绝。")
        await notice(db, invitation, invitation.recipient_id, "你已拒绝这份邀请。")
        await db.commit()
    return invitation_out(invitation, account.id, sender, recipient)


@router.post("/{invitation_id}/withdraw")
async def withdraw(invitation_id: UUID, db: DbSession, account: Member) -> InvitationOut:
    invitation, sender, recipient = await participant(
        db, invitation_id, account.id, lock=True, allow_blocked=True
    )
    require_party(account.id, invitation.sender_id)
    if invitation.status != "withdrawn":
        require_pending(invitation)
        invitation.status = "withdrawn"
        clear_pending_profile(invitation)
        await notice(db, invitation, invitation.recipient_id, "邀请方已撤回这份邀请。")
        await db.commit()
    return invitation_out(invitation, account.id, sender, recipient)


@router.get("/{invitation_id}/result")
async def result(invitation_id: UUID, db: DbSession, account: Member, response: Response) -> ResultOut:
    response.headers["Cache-Control"] = "private, no-store"
    invitation, sender, recipient = await participant(db, invitation_id, account.id)
    if invitation.status == "revoked":
        raise ApiError(410, "pair_result_revoked", "共享已撤销，此结果已关闭。")
    if status_of(invitation) == "expired":
        raise ApiError(410, "pair_invitation_expired", "邀请已过期，请由邀请方重新发起。")
    if invitation.status == "withdrawn":
        raise ApiError(410, "pair_invitation_withdrawn", "邀请已撤回，此地址没有可读的合盘结果。")
    if invitation.status != "accepted":
        raise ApiError(409, "pair_result_pending", "双方确认共享范围后才可查看合盘结果。")
    row = (
        await db.execute(
            select(PairAcceptance, PairSnapshot, PairSummary)
            .join(PairSnapshot, PairSnapshot.invitation_id == PairAcceptance.invitation_id)
            .join(PairSummary, PairSummary.invitation_id == PairSnapshot.invitation_id)
            .where(
                PairAcceptance.invitation_id == invitation.id, PairAcceptance.revoked_at.is_(None)
            )
        )
    ).one_or_none()
    if row is None:
        raise ApiError(410, "pair_result_revoked", "共享已撤销，此结果已关闭。")
    consent, snapshot, summary = row
    return ResultOut(
        invitation=invitation_out(invitation, account.id, sender, recipient),
        accepted_at=consent.accepted_at,
        scope=consent.scope,
        details=snapshot.calculation["relations"] if consent.scope == "details" else None,
        coverage=snapshot.calculation.get("coverage") if consent.scope == "details" else None,
        observation=observation(summary.counts),
        version=snapshot.version,
        counts=summary.counts,
        share_token=summary.token,
    )


@router.post("/{invitation_id}/revoke")
async def revoke(invitation_id: UUID, db: DbSession, account: Member) -> InvitationOut:
    invitation, sender, recipient = await participant(
        db, invitation_id, account.id, lock=True, allow_blocked=True
    )
    if invitation.status != "revoked":
        if invitation.status != "accepted":
            raise ApiError(409, "pair_result_unavailable", "双方尚未确认共享。")
        event = await db.get(PairAcceptance, invitation.id)
        snapshot = await db.get(PairSnapshot, invitation.id)
        event.revoked_at = utc_now()
        await db.delete(snapshot)
        invitation.status = "revoked"
        await notice(db, invitation, invitation.sender_id, "共享已撤销，合盘结果已关闭。")
        await notice(db, invitation, invitation.recipient_id, "共享已撤销，合盘结果已关闭。")
        await db.commit()
    return invitation_out(invitation, account.id, sender, recipient)
