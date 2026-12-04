import json
from datetime import datetime
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.dialects.mysql import insert

from app.accounts.auth import Member
from app.accounts.models import Account
from app.community.access import profile_card, visible_profile
from app.community.match_access import mutual_peers
from app.community.match_models import MatchingPreference
from app.community.models import CommunityPost, CommunityProfile, CommunityRelation, CommunityReport
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.readings.models import Reading, ReadingShare
from app.social.access import (
    apply_block, block_target,
    lock_participants,
    pair_blocked,
    pair_ids,
    pair_paused,
    require_pair_available,
)
from app.social.inbox import NoticeCategory, hidden_actors
from app.social.models import ChatMessage, ChatReport, ChatRoom, InboxEvent

router = APIRouter(prefix="/social", tags=["真人消息中心"])
CARD_KINDS = ("astro", "match-astro", "advanced-astro", "astro-transit", "bazi", "match-bazi", "ziwei")
Limit = Annotated[int, Query(ge=1, le=50)]


class RoomInput(BaseModel):
    username: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[a-zA-Z][a-zA-Z0-9_]{2,23}$")] | None = None
    peer_id: UUID | None = None
    via: Literal["matching"] | None = None

    @model_validator(mode="after")
    def exactly_one(self):
        if (self.username is None) == (self.peer_id is None):
            raise ValueError("请选择一位用户。")
        return self


class MessageInput(BaseModel):
    client_id: UUID
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)] | None = None
    share_id: UUID | None = None

    @model_validator(mode="after")
    def exactly_one(self):
        if (self.text is None) == (self.share_id is None):
            raise ValueError("请选择一条文字或一张授权卡片。")
        return self


class CursorInput(BaseModel):
    through: Annotated[int, Field(ge=0, le=2**53 - 1)]


class NotificationInput(BaseModel):
    enabled: bool


class ReportInput(BaseModel):
    message_id: UUID | None = None
    reason: Literal["harassment", "spam", "inappropriate", "other"]


def public_person(identifier: UUID, profile: CommunityProfile | None = None) -> dict:
    card = profile_card(profile) if profile else None
    return {"id": identifier, "name": (card and card.nickname) or "星友 · " + str(identifier)[-6:],
            "avatar": card.avatar if card else None}


async def peer_labels(db: DbSession, identifiers) -> dict:
    ids = set(identifiers)
    visible = {item.account_id: item for item in await db.scalars(select(CommunityProfile).where(CommunityProfile.account_id.in_(ids)))}
    return {identifier: public_person(identifier, visible.get(identifier)) for identifier in ids}


def member_rooms(owner: UUID):
    return or_(ChatRoom.first_id == owner, ChatRoom.second_id == owner)


async def owned_room(db: DbSession, owner: UUID, room_id: UUID, *, locked: bool = False) -> ChatRoom:
    query = select(ChatRoom).where(ChatRoom.id == room_id, member_rooms(owner))
    if locked:
        query = query.execution_options(populate_existing=True).with_for_update()
    item = await db.scalar(query)
    if item is None:
        raise ApiError(404, "social_room_missing", "找不到这条真人会话。")
    return item


def peer_id(room: ChatRoom, owner: UUID) -> UUID:
    return room.second_id if room.first_id == owner else room.first_id


def room_projection(room: ChatRoom, owner: UUID, peer: dict, blocked: bool, latest: ChatMessage | None = None) -> dict:
    mine = room.first_id == owner
    seen, received = (room.first_read, room.second_sent) if mine else (room.second_read, room.first_sent)
    return {
        "id": room.id, "peer": peer, "updated_at": room.updated_at,
        "read_through": seen, "received_through": received, "tail": room.tail, "unread": received > seen,
        "can_send": not blocked, "latest": ((latest.text or "")[:120] if latest.kind == "text" else "授权卡片") if latest else None,
    }


def paginate_statement(query, model, timestamp, before_at: datetime | None, before_id: UUID | None):
    if (before_at is None) != (before_id is None):
        raise ApiError(422, "invalid_page_cursor", "消息列表游标不完整。")
    if before_at is not None:
        query = query.where(or_(timestamp < before_at, and_(timestamp == before_at, model.id < before_id)))
    return query.order_by(timestamp.desc(), model.id.desc())


def cursor(rows, limit, timestamp):
    return {"at": getattr(rows[limit - 1], timestamp), "id": rows[limit - 1].id} if len(rows) > limit else None


def unread_room(owner: UUID):
    return or_(
        (ChatRoom.first_id == owner) & (ChatRoom.second_sent > ChatRoom.first_read),
        (ChatRoom.second_id == owner) & (ChatRoom.first_sent > ChatRoom.second_read),
    )


def visible_notices(owner: UUID, hidden: set[UUID]):
    return (InboxEvent.owner_id == owner, or_(InboxEvent.actor_id.is_(None), InboxEvent.actor_id.not_in(hidden)))


async def message_shares(db: DbSession, messages: list[ChatMessage]) -> dict:
    keys = {message.share_id for message in messages if message.share_id}
    if not keys:
        return {}
    return {item.id: item for item in await db.scalars(select(ReadingShare).where(
        ReadingShare.id.in_(keys), ReadingShare.expires_at > utc_now(), ReadingShare.revoked_at.is_(None),
    ))}


def message_projection(message: ChatMessage, owner: UUID, share: ReadingShare | None = None) -> dict:
    card = None
    if message.kind == "card":
        card = {"available": share is not None}
        if share:
            card["title"] = share.title
    return {
        "id": message.id, "room_id": message.room_id, "client_id": message.client_id if message.sender_id == owner else None,
        "sequence": message.sequence, "mine": message.sender_id == owner, "kind": message.kind,
        "text": message.text, "card": card, "sent_at": message.created_at,
    }


def share_grants(owner: UUID):
    return select(ReadingShare).outerjoin(Reading, Reading.id == ReadingShare.reading_id).where(
        ReadingShare.account_id == owner, ReadingShare.expires_at > utc_now(), ReadingShare.revoked_at.is_(None),
        or_(ReadingShare.report_id.is_not(None), Reading.kind.in_(CARD_KINDS)),
    )


@router.get("/cards")
async def eligible_cards(db: DbSession, account: Member) -> list[dict]:
    rows = await db.scalars(share_grants(account.id).order_by(ReadingShare.created_at.desc()).limit(50))
    return [{"id": row.id, "title": row.title, "summary": row.summary, "expires_at": row.expires_at} for row in rows]


async def permitted_match(request: Request, db: DbSession, owner: UUID, peer: UUID) -> bool:
    return request.app.state.settings.matching_available and peer in await mutual_peers(db, owner, {peer})


async def room_unavailable(request: Request, db: DbSession, room: ChatRoom, owner: UUID) -> bool:
    peer = peer_id(room, owner)
    return (await pair_blocked(db, owner, peer) or await pair_paused(db, owner, peer)
            or (room.matching_only and not await permitted_match(request, db, owner, peer)))


@router.post("/rooms")
async def open_room(payload: RoomInput, request: Request, db: DbSession, account: Member) -> dict:
    peer = payload.peer_id
    if peer is None:
        peer = await db.scalar(select(Account.id).where(Account.username == payload.username.lower()))
    if peer is None:
        raise ApiError(404, "social_user_missing", "该用户暂不可联系。")
    await require_pair_available(db, account.id, peer)
    first, second = pair_ids(account.id, peer)
    item = await db.scalar(select(ChatRoom).where(ChatRoom.first_id == first, ChatRoom.second_id == second).with_for_update())
    match_required = payload.via == "matching" or (item is None and await db.scalar(
        select(MatchingPreference.account_id).where(MatchingPreference.account_id.in_((account.id, peer))).limit(1)
    ) is not None)
    if match_required and not await permitted_match(request, db, account.id, peer):
        raise ApiError(403, "matching_contact_consent_required", "双方互相喜欢并保持匹配开启后可发起私聊。")
    if item is None:
        item = ChatRoom(first_id=first, second_id=second, matching_only=match_required)
        db.add(item)
        await db.flush()
    paused = item.matching_only and not await permitted_match(request, db, account.id, peer)
    result = room_projection(item, account.id, public_person(peer, await db.get(CommunityProfile, peer)), paused)
    await db.commit()
    return result


@router.get("/rooms")
async def rooms(
    request: Request, db: DbSession, account: Member, response: Response, limit: Limit = 20, unread: bool = False,
    before_at: AwareDatetime | None = None, before_id: UUID | None = None, anchor: UUID | None = None,
) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    query = select(ChatRoom).where(member_rooms(account.id), ChatRoom.tail > 0)
    if unread:
        query = query.where(unread_room(account.id))
    origin = await db.scalar(query.where(ChatRoom.id == anchor)) if anchor and not (before_at or before_id) else None
    if origin:
        query = query.where(or_(ChatRoom.updated_at < origin.updated_at, and_(
            ChatRoom.updated_at == origin.updated_at, ChatRoom.id <= origin.id,
        )))
    query = paginate_statement(query, ChatRoom, ChatRoom.updated_at, before_at, before_id)
    rows = (await db.scalars(query.limit(limit + 1))).all()
    selected = rows[:limit]
    peers = {row.id: peer_id(row, account.id) for row in selected}
    labels = await peer_labels(db, peers.values())
    latest = {row.room_id: row for row in await db.scalars(select(ChatMessage).join(
        ChatRoom, (ChatRoom.id == ChatMessage.room_id) & (ChatRoom.tail == ChatMessage.sequence),
    ).where(ChatMessage.room_id.in_(peers)))}
    hidden = await hidden_actors(db, account.id)
    match_contacts = {peers[row.id] for row in selected if row.matching_only}
    matching_allowed = await mutual_peers(db, account.id, match_contacts) if request.app.state.settings.matching_available else set()
    hidden.update(match_contacts - matching_allowed)
    return {
        "items": [
            room_projection(row, account.id, labels[peers[row.id]], peers[row.id] in hidden, latest.get(row.id))
            for row in selected
        ],
        "next": cursor(rows, limit, "updated_at"),
    }


@router.get("/rooms/{room_id}")
async def room_state(room_id: UUID, request: Request, db: DbSession, account: Member, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    item = await owned_room(db, account.id, room_id)
    other = peer_id(item, account.id)
    paused = await room_unavailable(request, db, item, account.id)
    return room_projection(item, account.id, public_person(other, await db.get(CommunityProfile, other)), paused)


@router.get("/rooms/{room_id}/messages")
async def messages(
    room_id: UUID, request: Request, db: DbSession, account: Member, response: Response, limit: Limit = 30,
    before: Annotated[int | None, Query(ge=1)] = None, after: Annotated[int | None, Query(ge=0)] = None,
) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    room = await owned_room(db, account.id, room_id)
    if before is not None and after is not None:
        raise ApiError(422, "invalid_page_cursor", "请选择向前或向后读取消息。")
    query = select(ChatMessage).where(ChatMessage.room_id == room_id)
    if before is not None:
        query = query.where(ChatMessage.sequence < before)
    if after is not None:
        query = query.where(ChatMessage.sequence > after).order_by(ChatMessage.sequence)
    else:
        query = query.order_by(ChatMessage.sequence.desc())
    fetched = (await db.scalars(query.limit(limit + 1))).all()
    selected = list(fetched[:limit])
    if after is None:
        selected.reverse()
    grants = {} if await room_unavailable(request, db, room, account.id) else await message_shares(db, selected)
    return {
        "items": [message_projection(item, account.id, grants.get(item.share_id)) for item in selected],
        "more": len(fetched) > limit,
    }


@router.post("/rooms/{room_id}/messages")
async def send_message(room_id: UUID, payload: MessageInput, request: Request, db: DbSession, account: Member) -> dict:
    visible = await owned_room(db, account.id, room_id)
    peer = peer_id(visible, account.id)
    await lock_participants(db, account.id, peer)
    blocked = await pair_blocked(db, account.id, peer, locked=True)
    room = await owned_room(db, account.id, room_id, locked=True)
    cannot_send = (blocked or await pair_paused(db, account.id, peer, locked=True)
                   or (room.matching_only and not await permitted_match(request, db, account.id, peer)))
    fingerprint = sha256(json.dumps([payload.text, str(payload.share_id)], ensure_ascii=False).encode()).hexdigest()
    prior = await db.scalar(select(ChatMessage).where(
        ChatMessage.room_id == room_id, ChatMessage.sender_id == account.id, ChatMessage.client_id == payload.client_id,
    ).with_for_update())
    if prior:
        if prior.request_hash != fingerprint:
            raise ApiError(409, "idempotency_conflict", "该消息编号已用于其他内容。")
        grants = {} if cannot_send else await message_shares(db, [prior])
        return message_projection(prior, account.id, grants.get(prior.share_id))
    if cannot_send:
        raise ApiError(403, "social_pair_unavailable", "当前关系状态下无法向对方发送内容。")
    share = None
    if payload.share_id:
        share = await db.scalar(share_grants(account.id).where(
            ReadingShare.id == payload.share_id,
        ).with_for_update())
        if share is None:
            raise ApiError(404, "social_card_missing", "该卡片已失效或没有授权。")
    room.tail += 1
    if room.first_id == account.id:
        room.first_sent = room.tail
    else:
        room.second_sent = room.tail
    room.updated_at = utc_now()
    item = ChatMessage(
        room_id=room.id, sender_id=account.id, client_id=payload.client_id, sequence=room.tail,
        kind="card" if share else "text", text=payload.text, share_id=payload.share_id, request_hash=fingerprint,
    )
    db.add(item)
    await db.flush()
    result = message_projection(item, account.id, share)
    await db.commit()
    return result


@router.put("/rooms/{room_id}/read")
async def mark_room_read(room_id: UUID, payload: CursorInput, db: DbSession, account: Member) -> dict:
    room = await owned_room(db, account.id, room_id, locked=True)
    if payload.through > room.tail:
        raise ApiError(422, "invalid_read_cursor", "已读位置超出了当前会话。")
    field = "first_read" if room.first_id == account.id else "second_read"
    through = max(payload.through, getattr(room, field))
    setattr(room, field, through)
    await db.commit()
    return {"through": through}


@router.get("/rooms/{room_id}/messages/{message_id}/card")
async def read_card(room_id: UUID, message_id: UUID, request: Request, db: DbSession, account: Member, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    room = await owned_room(db, account.id, room_id)
    if not await room_unavailable(request, db, room, account.id):
        item = await db.scalar(select(ChatMessage).where(
            ChatMessage.id == message_id, ChatMessage.room_id == room_id, ChatMessage.kind == "card",
        ))
        if item and (share := (await message_shares(db, [item])).get(item.share_id)):
            return {"title": share.title, "summary": share.summary, "expires_at": share.expires_at}
    raise ApiError(404, "social_card_missing", "该卡片已失效或没有授权。")


@router.get("/blocks")
async def blocks(db: DbSession, account: Member, response: Response) -> list[dict]:
    response.headers["Cache-Control"] = "private, no-store"
    rows = (await db.scalars(select(CommunityRelation).where(
        CommunityRelation.kind == "block", CommunityRelation.actor_id == account.id,
    ).order_by(CommunityRelation.created_at.desc()))).all()
    labels = await peer_labels(db, (item.target_id for item in rows if not item.block_alias))
    return [
        {**({"id": row.block_alias, "name": "匿名星友", "avatar": None} if row.block_alias else labels[row.target_id]),
         "created_at": row.created_at}
        for row in rows
    ]


@router.put("/blocks/{peer}")
async def block_user(peer: UUID, db: DbSession, account: Member) -> dict:
    await lock_participants(db, account.id, peer)
    await apply_block(db, account.id, peer)
    await db.commit()
    return {"blocked": True}


@router.delete("/blocks/{peer}", status_code=204)
async def unblock_user(peer: UUID, db: DbSession, account: Member):
    peer = await block_target(db, account.id, peer)
    await lock_participants(db, account.id, peer)
    await db.execute(delete(CommunityRelation).where(
        CommunityRelation.kind == "block", CommunityRelation.actor_id == account.id, CommunityRelation.target_id == peer,
    ))
    await db.commit()


@router.post("/rooms/{room_id}/reports")
async def report_message(room_id: UUID, payload: ReportInput, db: DbSession, account: Member) -> dict:
    room = await owned_room(db, account.id, room_id)
    peer = peer_id(room, account.id)
    await lock_participants(db, account.id, peer)
    evidence = {}
    if payload.message_id:
        message = await db.scalar(select(ChatMessage).where(
            ChatMessage.id == payload.message_id, ChatMessage.room_id == room_id, ChatMessage.sender_id == peer,
        ))
        if message is None:
            raise ApiError(404, "social_report_missing", "该消息不可举报。")
        evidence = {"body": message.text, "message_kind": message.kind}
    subject = str(payload.message_id) if payload.message_id else "account"
    stmt = insert(ChatReport).values(
        reporter_id=account.id, target_id=peer, room_id=room_id, message_id=payload.message_id, subject=subject,
        reason=payload.reason, status="received", created_at=utc_now(),
    )
    await db.execute(stmt.on_duplicate_key_update(id=ChatReport.id))
    item = await db.scalar(select(ChatReport).where(
        ChatReport.reporter_id == account.id, ChatReport.room_id == room_id, ChatReport.subject == subject,
    ).with_for_update())
    labels = {"harassment": "骚扰攻击", "spam": "广告或垃圾信息", "inappropriate": "不当内容", "other": "其他"}
    receipt = insert(CommunityReport).values(
        id=item.id, reporter_id=account.id, target_account=peer, target_kind="chat", target_id=item.id,
        reason=labels[item.reason], details="", evidence=evidence, status="received",
        created_at=item.created_at, updated_at=item.created_at,
    )
    await db.execute(receipt.on_duplicate_key_update(id=CommunityReport.id))
    status = await db.scalar(select(CommunityReport.status).where(CommunityReport.id == item.id))
    result = {"id": item.id, "status": status}
    await db.commit()
    return result


@router.get("/inbox")
async def inbox_summary(response: Response, db: DbSession, account: Member) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    chat = await db.scalar(select(func.count()).select_from(ChatRoom).where(unread_room(account.id)))
    pairs = await db.execute(select(InboxEvent.category, func.count()).where(
        *visible_notices(account.id, await hidden_actors(db, account.id)), InboxEvent.read_at.is_(None),
    ).group_by(InboxEvent.category))
    return {"enabled": (account.details or {}).get("social_notifications", True), "unread": {"chat": chat, **dict(pairs.all())}}


@router.put("/notification-settings")
async def notifications(payload: NotificationInput, db: DbSession, account: Member) -> dict:
    item = await db.get(Account, account.id, with_for_update=True, populate_existing=True)
    item.details = {**(item.details or {}), "social_notifications": payload.enabled}
    await db.commit()
    return {"enabled": payload.enabled}


async def notice_context(db: DbSession, owner: UUID, rows: list[InboxEvent]) -> dict:
    actors = {row.actor_id for row in rows if row.actor_id}
    profiles = {row.account_id: row for row in await db.scalars(select(CommunityProfile).where(
        CommunityProfile.account_id.in_(actors), visible_profile(owner),
    ))} if actors else {}
    following = set(await db.scalars(select(CommunityRelation.target_id).where(
        CommunityRelation.actor_id == owner, CommunityRelation.target_id.in_(profiles.keys()), CommunityRelation.kind == "follow",
    ))) if profiles else set()
    posts = {row.target_id for row in rows if row.target_kind == "community_post"}
    public_posts = {post.id: post for post in await db.scalars(select(CommunityPost).join(
        CommunityProfile, CommunityProfile.account_id == CommunityPost.account_id,
    ).where(CommunityPost.id.in_(posts), CommunityPost.account_id == owner,
            CommunityPost.status == "published", visible_profile(owner)))} if posts else {}

    projected = {}
    for row in rows:
        actor = profiles.get(row.actor_id)
        context = {"actor": public_person(row.actor_id, actor)} if actor else {}
        if row.target_kind == "community_profile":
            context.update(target_available=bool(actor), following=row.actor_id in following)
        if row.target_kind == "community_post":
            post = public_posts.get(row.target_id)
            context["target_available"] = bool(post)
            if post:
                context["preview"] = " ".join(post.body.split())[:72]
        projected[row.id] = context
    return projected


@router.get("/notices")
async def notices(
    category: NoticeCategory, db: DbSession, account: Member, response: Response, unread: bool = False, limit: Limit = 20,
    before_at: AwareDatetime | None = None, before_id: UUID | None = None, anchor: UUID | None = None,
    interaction_kind: Literal["follow", "post"] | None = None, include_context: bool = False,
) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    query = select(InboxEvent).where(
        *visible_notices(account.id, await hidden_actors(db, account.id)), InboxEvent.category == category,
    )
    if category == "interaction" and interaction_kind:
        query = query.where(InboxEvent.target_kind == ("community_profile" if interaction_kind == "follow" else "community_post"))
    if unread:
        query = query.where(InboxEvent.read_at.is_(None))
    origin = await db.scalar(query.where(InboxEvent.id == anchor)) if anchor and not (before_at or before_id) else None
    if origin:
        query = query.where(or_(InboxEvent.created_at < origin.created_at, and_(
            InboxEvent.created_at == origin.created_at, InboxEvent.id <= origin.id,
        )))
    query = paginate_statement(query, InboxEvent, InboxEvent.created_at, before_at, before_id)
    rows = (await db.scalars(query.limit(limit + 1))).all()
    shown = rows[:limit]
    contexts = await notice_context(db, account.id, shown) if include_context and category == "interaction" else {}
    return {
        "items": [
            {"id": row.id, "title": row.title, "summary": row.summary, "target_kind": row.target_kind,
             "target_id": row.target_id, "unread": row.read_at is None, "created_at": row.created_at, **contexts.get(row.id, {})}
            for row in shown
        ],
        "next": cursor(rows, limit, "created_at"),
    }


@router.put("/notices/{notice_id}/read", status_code=204)
async def read_notice(notice_id: UUID, db: DbSession, account: Member):
    await db.execute(update(InboxEvent).where(
        InboxEvent.owner_id == account.id, InboxEvent.id == notice_id, InboxEvent.read_at.is_(None),
    ).values(read_at=utc_now()))
    await db.commit()
