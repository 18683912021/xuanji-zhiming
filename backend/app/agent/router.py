import asyncio
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4, uuid5

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic_ai.exceptions import UnexpectedModelBehavior, UsageLimitExceeded
from sqlalchemy import func, or_, select, update

from app.accounts.auth import Member
from app.accounts.models import Account, BirthProfile
from app.agent.evidence import citation_reading_id, reading_snapshot, report_snapshot
from app.agent.models import Conversation, OfficialRoom, Turn
from app.agent.private_roles import owned_role
from app.agent.private_roles import router as private_roles_router
from app.agent.prompts import PROMPT_VERSION, READING_LABELS, ROLES, supports_reading, uses_default_profile
from app.agent.schemas import (
    Citation,
    ConversationInput,
    ConversationOut,
    ConversationUpdate,
    PrivateRoleSnapshot,
    Reply,
    Role,
    TurnInput,
    TurnOut,
    TurnStop,
)
from app.agent.workflow import TurnContext, ask_for_input, run_model
from app.benefits.quota import has_unlimited_quota, lock_account, reserve, settle
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.core.participation import eligible_accounts
from app.readings.models import Reading, ReadingReport
from app.readings.reports import own_report
from app.readings.router import owned_reading

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ai", tags=["AI 对话"])
router.include_router(private_roles_router)


async def owned_conversation(db: DbSession, account: Member, conversation_id: UUID, *, lock=False):
    query = select(Conversation).where(
        Conversation.id == conversation_id, Conversation.account_id == account.id
    )
    if lock:
        query = query.with_for_update()
    conversation = await db.scalar(query)
    if conversation is None:
        raise ApiError(404, "conversation_not_found", "对话不存在。")
    return conversation


@router.get("/roles")
async def roles(request: Request) -> list[dict]:
    ready = request.app.state.agent is not None
    return [
        {
            "id": role,
            "name": spec["name"],
            "opening": spec["opening"],
            "scope": spec["scope"],
            "reading_kinds": spec["reading_kinds"],
            "reading_labels": [READING_LABELS[kind] for kind in spec["reading_kinds"]],
            "example": spec["example"],
            "model_available": ready,
        }
        for role, spec in ROLES.items()
    ]


@router.get("/roles/participation")
async def role_participation(request: Request, response: Response, db: DbSession) -> dict[str, int]:
    settings = request.app.state.settings
    total = func.count(Conversation.account_id.distinct())
    replied = select(Turn.id).where(
        Turn.conversation_id == Conversation.id, Turn.status == "complete", Turn.model.is_not(None),
        Turn.reply["needs_input"].as_boolean().is_not(True),
    ).exists()
    response.headers["Cache-Control"] = "no-store"
    rows = await db.execute(
        select(Conversation.role, total)
        .join(Account, Account.id == Conversation.account_id)
        .where(Conversation.role.in_(ROLES), Conversation.role_snapshot.is_(None), replied,
               *eligible_accounts(settings))
        .group_by(Conversation.role)
        .having(total >= settings.participation_min_accounts)
    )
    return dict(rows.all())


def ordinary_conversations(account_id: UUID, role: str):
    has_reading_turn = select(Turn.id).where(Turn.conversation_id == Conversation.id, Turn.task == "reading").exists()
    return select(Conversation).where(
        Conversation.account_id == account_id, Conversation.role == role,
        Conversation.role_snapshot.is_(None), Conversation.reading_id.is_(None),
        Conversation.report_id.is_(None),
        Conversation.dream_context.is_(None), ~has_reading_turn,
    )


@router.get("/roles/{role}/room")
async def official_room(role: Role, db: DbSession, account: Member, response: Response) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    room = await db.get(OfficialRoom, (account.id, role))
    archived = None
    if room is None:
        archived = await db.scalar(ordinary_conversations(account.id, role).where(
            Conversation.archived.is_(True),
            select(Turn.id).where(Turn.conversation_id == Conversation.id).exists(),
        ).order_by(Conversation.updated_at.desc(), Conversation.id.desc()).limit(1))
    return {"conversation_id": room.conversation_id if room else None, "archived_id": archived.id if archived else None}


@router.get("/roles/{role}/reports")
async def compatible_reports(
    role: Role, db: DbSession, account: Member, response: Response,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
) -> dict:
    response.headers["Cache-Control"] = "private, no-store"
    kind = ReadingReport.source["kind"].as_string()
    query = select(ReadingReport.id, ReadingReport.title, ReadingReport.created_at, kind).where(
        ReadingReport.account_id == account.id,
    )
    if role != "report":
        query = query.where(kind.in_(ROLES[role]["reading_kinds"]))
    rows = (await db.execute(query.order_by(ReadingReport.created_at.desc(), ReadingReport.id.desc())
                            .offset(offset).limit(25))).all()
    return {"items": [{"id": identifier, "title": title, "created_at": created, "kind": source_kind}
                      for identifier, title, created, source_kind in rows[:24]], "more": len(rows) > 24}


@router.post("/conversations", status_code=201)
async def create_conversation(
    payload: ConversationInput, db: DbSession, account: Member,
    key: Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=72)] = None,
) -> ConversationOut:
    conversation_id = uuid4()
    if key is not None:
        conversation_id = uuid5(account.id, "conversation:" + key)
        await lock_account(db, account.id)
        previous = await db.scalar(select(Conversation).where(
            Conversation.id == conversation_id, Conversation.account_id == account.id,
        ).with_for_update())
        if previous is not None:
            if (previous.role != payload.role or previous.report_id != payload.report_id
                    or previous.reading_id != payload.reading_id):
                raise ApiError(409, "conversation_source_changed", "对话资料已更新，请重新打开对话。")
            return ConversationOut.model_validate(previous)
    if payload.private_role_id is not None:
        await owned_role(payload.private_role_id, db, account)
        raise ApiError(410, "private_role_retired", "可以回看原私有角色对话。请选择官方角色开始对话。")
    domain = payload.role
    report = None
    if payload.report_id is not None:
        if payload.reading_id is not None or payload.dream_context is not None:
            raise ApiError(422, "conflicting_references", "一次对话可引用一份报告或一条原始记录。")
        if key is None:
            await lock_account(db, account.id)
        report = await own_report(payload.report_id, db, account)
        if domain != "report" and not supports_reading(domain, report.source.get("kind", "")):
            raise ApiError(422, "unsupported_report", "请选择与这个角色擅长范围相符的报告。")
        existing = await db.scalar(select(Conversation).where(
            Conversation.account_id == account.id, Conversation.role == domain,
            Conversation.report_id == report.id,
        ).order_by(Conversation.updated_at.desc(), Conversation.id.desc()).limit(1))
        if existing is not None:
            return ConversationOut.model_validate(existing)
    if payload.dream_context is not None and (domain != "dream" or payload.reading_id is None):
        raise ApiError(422, "invalid_dream_context", "梦境线索需关联一份私人梦境记录。")
    if payload.reading_id is not None:
        reading = await owned_reading(db, account, payload.reading_id)
        if not supports_reading(domain, reading.kind):
            raise ApiError(422, "unsupported_reading", "此角色无法解读该类体验。")
    conversation = Conversation(
        id=conversation_id,
        account_id=account.id,
        role=domain,
        title=payload.title or (report.title if report is not None else ROLES[domain]["name"]),
        role_snapshot=None,
        reading_id=payload.reading_id,
        report_id=payload.report_id,
        dream_context=payload.dream_context.model_dump() if payload.dream_context else None,
    )
    db.add(conversation)
    await db.commit()
    return ConversationOut.model_validate(conversation)


@router.get("/conversations")
async def list_conversations(
    db: DbSession,
    account: Member,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    archived: bool = False,
    search: Annotated[str, Query(max_length=96)] = "",
    before_id: UUID | None = None,
    before_at: datetime | None = None,
) -> list[ConversationOut]:
    latest_message = (
        select(func.left(func.coalesce(Turn.reply["text"].as_string(), Turn.question), 160))
        .where(Turn.conversation_id == Conversation.id)
        .order_by(Turn.created_at.desc(), Turn.id.desc()).limit(1).scalar_subquery()
    )
    query = select(Conversation, latest_message).where(
        Conversation.account_id == account.id, Conversation.archived == archived
    )
    if before_at is not None and before_id is not None:
        query = query.where((Conversation.updated_at < before_at)
                            | ((Conversation.updated_at == before_at) & (Conversation.id < before_id)))
    if term := search.strip():
        matching_roles = [key for key, spec in ROLES.items() if any(
            term.casefold() in name.casefold() for name in (spec["name"], spec["legacy_name"])
        )]
        role_name = func.json_unquote(func.json_extract(Conversation.role_snapshot, "$.name"))
        query = query.where(or_(Conversation.title.icontains(term, autoescape=True),
                               role_name.icontains(term, autoescape=True), Conversation.role.in_(matching_roles),
                               latest_message.icontains(term, autoescape=True)))
    rows = await db.execute(
        query.order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [ConversationOut.model_validate(row).model_copy(update={"latest_message": latest}) for row, latest in rows]


@router.delete("/conversations/{conversation_id}", status_code=204)
async def delete_conversation(conversation_id: UUID, db: DbSession, account: Member):
    await lock_account(db, account.id)
    conversation = await owned_conversation(db, account, conversation_id, lock=True)
    if await db.scalar(
        select(Turn.id).where(
            Turn.conversation_id == conversation.id,
            Turn.status == "running",
            Turn.lease_until > utc_now(),
        )
    ):
        raise ApiError(409, "turn_running", "请先停止正在生成的消息。")
    await db.delete(conversation)
    await db.commit()


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: UUID, db: DbSession, account: Member
) -> ConversationOut:
    return ConversationOut.model_validate(await owned_conversation(db, account, conversation_id))


@router.put("/conversations/{conversation_id}")
async def update_conversation(
    conversation_id: UUID, payload: ConversationUpdate, db: DbSession, account: Member
) -> ConversationOut:
    await lock_account(db, account.id)
    item = await owned_conversation(db, account, conversation_id, lock=True)
    was_archived = item.archived
    if payload.title is not None:
        item.title = payload.title
    if payload.archived is not None:
        item.archived = payload.archived
    if "reading_id" in payload.model_fields_set:
        if payload.reading_id is not None:
            reading = await owned_reading(db, account, payload.reading_id)
            if not supports_reading(item.role, reading.kind):
                raise ApiError(422, "unsupported_reading", "此角色无法解读该类体验。")
        if item.reading_id != payload.reading_id:
            item.dream_context = None
        item.reading_id = payload.reading_id
        item.report_id = None
    room = await db.get(OfficialRoom, (account.id, item.role), with_for_update=True)
    if room and room.conversation_id == item.id and (item.archived or item.reading_id is not None or item.report_id is not None):
        await db.delete(room)
    elif room is None and was_archived and not item.archived:
        await db.flush()
        ordinary = await db.scalar(ordinary_conversations(account.id, item.role).where(Conversation.id == item.id))
        if ordinary and await db.scalar(select(Turn.id).where(Turn.conversation_id == item.id).limit(1)):
            db.add(OfficialRoom(account_id=account.id, role=item.role, conversation_id=item.id))
    item.updated_at = utc_now()
    await db.commit()
    return ConversationOut.model_validate(item)


def turn_out(turn: Turn) -> TurnOut:
    chunks = turn.stream_chunks or []
    reference = (turn.usage or {}).get("reference_reading_id")
    report_reference = (turn.usage or {}).get("reference_report_id")
    result = TurnOut.model_validate(turn).model_copy(update={
        "reference_reading_id": UUID(reference) if reference else None,
        "reference_report_id": UUID(report_reference) if report_reference else None,
        "partial_text": "".join(chunks) if turn.status in ("running", "stopped") else "",
        "last_seq": len(chunks),
    })
    if turn.status == "running" and turn.lease_until <= utc_now():
        return result.model_copy(update={"status": "stopped", "error_code": "interrupted"})
    return result


@router.get("/conversations/{conversation_id}/turns")
async def list_turns(
    conversation_id: UUID,
    db: DbSession,
    account: Member,
    before: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> list[TurnOut]:
    await owned_conversation(db, account, conversation_id)
    query = select(Turn).where(Turn.conversation_id == conversation_id)
    if before is not None:
        anchor = await db.scalar(query.where(Turn.id == before))
        if anchor is None:
            raise ApiError(404, "turn_not_found", "消息不存在。")
        query = query.where(
            (Turn.created_at < anchor.created_at)
            | ((Turn.created_at == anchor.created_at) & (Turn.id < anchor.id))
        )
    rows = await db.scalars(query.order_by(Turn.created_at.desc(), Turn.id.desc()).limit(limit))
    return [turn_out(row) for row in reversed(rows.all())]


@dataclass
class PreparedTurn:
    output: TurnOut
    attempt_id: UUID
    owner_id: UUID
    context: TurnContext | None = None
    worker: asyncio.Task | None = None
    incremental: bool = False
    cursor: int = 0


def history_matches(row: Turn, reference: str | None, report_reference: str | None = None) -> bool:
    previous_report = (row.usage or {}).get("reference_report_id")
    if previous_report or report_reference:
        return row.task == "reading" and report_reference is not None and previous_report == report_reference
    if row.task == "general":
        # Older clients could label a source-bearing reply as general.
        return not (row.usage or {}).get("reference_reading_id") and not any(
            citation_reading_id(item) for item in (row.reply or {}).get("citations", [])
        )
    if reference is None:
        return False
    if row.usage and "reference_reading_id" in row.usage:
        return row.usage["reference_reading_id"] == reference
    return any(citation_reading_id(item) == reference for item in (row.reply or {}).get("citations", []))


def turn_quota_kind(row: Turn):
    return "deep" if (row.usage or {}).get("quota_kind") == "deep" else "ai"


async def prepare_turn(
    conversation_id: UUID, payload: TurnInput, request: Request, db: DbSession, account: Member
) -> PreparedTurn:
    await lock_account(db, account.id)
    conversation = await owned_conversation(db, account, conversation_id, lock=True)
    return await prepare_conversation_turn(conversation, payload, request, db, account)


async def prepare_official_turn(role: Role, payload: TurnInput, request: Request, db: DbSession, account: Member) -> PreparedTurn:
    if payload.task != "general" or payload.reference_reading_id is not None or payload.reference_report_id is not None:
        raise ApiError(422, "official_room_general_only", "请在原记录里打开专属解读。")
    await lock_account(db, account.id)
    room = await db.get(OfficialRoom, (account.id, role), with_for_update=True)
    if room:
        conversation = await owned_conversation(db, account, room.conversation_id, lock=True)
    else:
        conversation = Conversation(id=uuid4(), account_id=account.id, role=role, title=ROLES[role]["name"])
        db.add(conversation)
        await db.flush()
        db.add(OfficialRoom(account_id=account.id, role=role, conversation_id=conversation.id))
    return await prepare_conversation_turn(conversation, payload, request, db, account)


async def prepare_conversation_turn(
    conversation: Conversation, payload: TurnInput, request: Request, db: DbSession, account: Member
) -> PreparedTurn:
    now = utc_now()
    prior = await db.scalar(
        select(Turn).where(
            Turn.conversation_id == conversation.id,
            Turn.client_message_id == payload.client_message_id,
        )
    )
    cursor = payload.after_seq if payload.resume_attempt else 0
    if payload.resume_attempt is not None and (prior is None or prior.attempt_id != payload.resume_attempt):
        raise ApiError(409, "turn_attempt_changed", "此消息的生成尝试已经变更。")
    if prior is not None:
        if prior.question != payload.text or prior.task != payload.task:
            raise ApiError(409, "idempotency_conflict", "该消息编号已用于其他内容。")
        prior_state = turn_out(prior)
        if prior_state.status == "running":
            if payload.stream_version == 1 and not payload.retry:
                return PreparedTurn(prior_state, prior.attempt_id, account.id, worker=request.app.state.ai_workers.get(prior.attempt_id), incremental=True, cursor=cursor)
            raise ApiError(409, "turn_running", "此消息正在生成。")
        if prior_state.status == "complete" or not payload.retry:
            return PreparedTurn(prior_state, prior.attempt_id, account.id, incremental=payload.stream_version == 1, cursor=cursor)
    elif payload.retry:
        raise ApiError(404, "turn_not_found", "待重试的消息不存在。")

    if conversation.role_snapshot is not None:
        raise ApiError(409, "private_role_retired", "私有角色对话可回看。请选择官方角色开始对话。")
    if conversation.archived:
        raise ApiError(409, "conversation_archived", "请先恢复此会话再继续发送。")
    active = await db.scalar(
        select(Turn.id).where(
            Turn.conversation_id == conversation.id,
            Turn.status == "running",
            Turn.lease_until > now,
        )
    )
    if active is not None:
        raise ApiError(409, "turn_running", "此对话已有一条消息正在生成。")

    snapshot, facts = None, {}
    reference_id = conversation.reading_id if payload.task == "reading" else None
    report_id = conversation.report_id if payload.task == "reading" else None
    if ("reference_reading_id" in payload.model_fields_set and payload.reference_reading_id != reference_id):
        raise ApiError(409, "turn_source_changed", "关联资料已更新。请重新打开会话核对资料后再发送。")
    reference = str(reference_id) if reference_id is not None else None
    report_reference = str(report_id) if report_id is not None else None
    if "reference_report_id" in payload.model_fields_set and payload.reference_report_id != report_id:
        raise ApiError(409, "turn_source_changed", "报告引用已更新。请重新打开对话后再发送。")
    if prior is not None and prior.usage:
        if ("reference_reading_id" in prior.usage and prior.usage["reference_reading_id"] != reference
                or prior.usage.get("reference_report_id") != report_reference):
            raise ApiError(409, "turn_source_changed", "关联资料已更新。请按当前资料发送一条新消息。")
    if report_id is not None:
        snapshot, facts = report_snapshot(await own_report(report_id, db, account))
    elif reference_id is not None:
        reading = await db.scalar(
            select(Reading).where(
                Reading.id == reference_id, Reading.account_id == account.id
            )
        )
        if (reading is not None and supports_reading(conversation.role, reading.kind, legacy=True)
                and (reading.kind != "dream" or any((conversation.dream_context or {}).values()))):
            snapshot, facts = reading_snapshot(reading, conversation.dream_context)

    history_query = select(Turn).where(
        Turn.conversation_id == conversation.id, Turn.status == "complete"
    )
    if prior is not None:
        history_query = history_query.where((Turn.created_at < prior.created_at)
                                            | ((Turn.created_at == prior.created_at) & (Turn.id < prior.id)))
    rows = await db.scalars(history_query.order_by(Turn.created_at.desc(), Turn.id.desc()).limit(24))
    authorized = [row for row in rows if history_matches(row, reference if snapshot else None, report_reference)]
    personal = None
    if payload.task == "general" and uses_default_profile(conversation.role, payload.text):
        profile = await db.scalar(select(BirthProfile).where(
            BirthProfile.account_id == account.id, BirthProfile.is_default.is_(True),
        ))
        if profile is not None:
            personal = (profile.birth, profile.details)
    context = TurnContext(
        role=conversation.role,
        task=payload.task,
        question=payload.text,
        history=[
            {"question": row.question[:450], "answer": (row.reply or {}).get("text", "")[:750]}
            for row in reversed(authorized[:6])
        ],
        history_summary=[row.question[:150] for row in reversed(authorized[6:10])],
        reference_id=(report_id or reference_id) if snapshot else None,
        snapshot=snapshot,
        facts=facts,
        default_profile=personal,
        private_role=(PrivateRoleSnapshot.model_validate(conversation.role_snapshot).model_dump(mode="json")
                      if conversation.role_snapshot else None),
    )
    clarification = ask_for_input(context)
    state = request.app.state
    if clarification is None and state.agent is None:
        raise ApiError(503, "model_not_configured", "模型服务尚未配置。")

    if prior is None:
        turn = Turn(
            id=uuid4(),
            conversation_id=conversation.id,
            client_message_id=payload.client_message_id,
            question=payload.text,
            task=payload.task,
        )
        db.add(turn)
    else:
        turn = prior
    turn.attempt_id = uuid4()
    turn.stream_chunks = None
    turn.status = "complete" if clarification else "running"
    turn.reply = clarification.model_dump(mode="json") if clarification else None
    turn.model = None if clarification else state.settings.ai_model
    turn.prompt_version = PROMPT_VERSION
    turn.error_code = None
    quota_kind = "deep" if payload.task == "reading" else "ai"
    turn.usage = {"reference_reading_id": reference, "quota_kind": quota_kind}
    if report_reference is not None:
        turn.usage["reference_report_id"] = report_reference
    turn.updated_at = conversation.updated_at = now
    turn.lease_until = now + timedelta(seconds=state.settings.ai_timeout_seconds + 15)
    if clarification is None:
        reason = "deep_reading" if quota_kind == "deep" else "assistant_answer"
        await reserve(db, account.id, quota_kind, "turn:" + turn.id.hex, reason,
                      turn.attempt_id, turn.lease_until, now=now,
                      unlimited=has_unlimited_quota(account, state.settings))
    await db.commit()
    prepared = PreparedTurn(turn_out(turn), turn.attempt_id, account.id, None if clarification else context, incremental=payload.stream_version == 1)
    if prepared.context is not None:
        if payload.stream_version == 1:
            async def publish(text: str):
                async with state.sessions() as segment_db:
                    row = await segment_db.get(Turn, prepared.output.id, with_for_update=True)
                    if row is None or row.attempt_id != prepared.attempt_id or row.status != "running":
                        raise asyncio.CancelledError
                    row.stream_chunks = [*(row.stream_chunks or []), text]
                    await segment_db.commit()
            prepared.context.publish = publish
        workers = state.ai_workers
        worker = asyncio.create_task(generate(request, prepared))
        prepared.worker = workers[turn.attempt_id] = worker
        worker.add_done_callback(lambda task: workers.pop(prepared.attempt_id, None))
    return prepared


async def finish_turn(
    request: Request,
    prepared: PreparedTurn,
    status: str,
    *,
    reply: Reply | None = None,
    error_code: str | None = None,
    usage: dict | None = None,
) -> TurnOut:
    async with request.app.state.sessions() as db:
        await lock_account(db, prepared.owner_id)
        now = utc_now()
        row = await db.get(Turn, prepared.output.id, with_for_update=True)
        if row is None or row.attempt_id != prepared.attempt_id:
            return prepared.output
        if row.status != "running":
            return turn_out(row)
        delivered = await settle(
            db, prepared.owner_id, turn_quota_kind(row), "turn:" + row.id.hex, prepared.attempt_id,
            delivered=status == "complete", outcome=error_code, now=now,
        )
        if status == "complete" and not delivered:
            status, reply, error_code = "failed", None, "model_timeout"
        row.status = status
        row.updated_at = now
        row.usage = {**(row.usage or {}), **(usage or {})}
        row.error_code = error_code
        row.reply = reply.model_dump(mode="json") if reply else None
        await db.execute(update(Conversation).where(Conversation.id == row.conversation_id)
                         .values(updated_at=now))
        await db.commit()
        return turn_out(row)


async def generate(request: Request, prepared: PreparedTurn) -> TurnOut:
    state = request.app.state
    try:
        async with asyncio.timeout(state.settings.ai_timeout_seconds):
            async with state.ai_slots:
                reply, usage = await run_model(state, prepared.context)
    except asyncio.CancelledError:
        return await finish_turn(request, prepared, "stopped", error_code="interrupted")
    except TimeoutError:
        return await finish_turn(request, prepared, "failed", error_code="model_timeout")
    except UsageLimitExceeded:
        logger.info("Agent turn reached its model usage limit for %s chat", prepared.context.task)
        return await finish_turn(request, prepared, "failed", error_code="model_limit")
    except UnexpectedModelBehavior:
        return await finish_turn(request, prepared, "failed", error_code="model_unverified")
    except Exception as error:
        logger.warning("Agent turn %s failed (%s)", prepared.output.id, type(error).__name__)
        return await finish_turn(request, prepared, "failed", error_code="model_failed")
    return await finish_turn(request, prepared, "complete", reply=reply, usage=usage)


@router.post("/conversations/{conversation_id}/turns", response_class=EventSourceResponse)
async def send(
    request: Request,
    prepared: Annotated[PreparedTurn, Depends(prepare_turn, scope="function")],
) -> AsyncIterator[ServerSentEvent]:
    async for event in stream_turn(request, prepared):
        yield event


@router.post("/roles/{role}/room/turns", response_class=EventSourceResponse)
async def send_to_official_room(
    request: Request,
    prepared: Annotated[PreparedTurn, Depends(prepare_official_turn, scope="function")],
) -> AsyncIterator[ServerSentEvent]:
    async for event in stream_turn(request, prepared):
        yield event


async def stream_turn(request: Request, prepared: PreparedTurn) -> AsyncIterator[ServerSentEvent]:
    if not prepared.incremental:
        if prepared.worker is not None:
            yield ServerSentEvent(event="status", data=prepared.output)
            yield ServerSentEvent(event="result", data=await asyncio.shield(prepared.worker))
        else:
            yield ServerSentEvent(event="result", data=prepared.output)
        return
    cursor = prepared.cursor
    if prepared.output.status == "running":
        yield ServerSentEvent(event="status", data=prepared.output.model_copy(update={"partial_text": "", "last_seq": 0}))
    while True:
        async with request.app.state.sessions() as db:
            row = await db.get(Turn, prepared.output.id)
            if row is None or row.attempt_id != prepared.attempt_id:
                yield ServerSentEvent(event="result", data=prepared.output.model_copy(update={"status": "stopped", "error_code": "turn_attempt_changed"}))
                return
            state = turn_out(row)
            chunks = row.stream_chunks or []
        if state.status != "failed":
            for seq, text in enumerate(chunks[cursor:], cursor + 1):
                yield ServerSentEvent(event="delta", data={
                    "id": state.id, "client_message_id": state.client_message_id,
                    "attempt_id": state.attempt_id, "seq": seq, "text": text,
                })
                cursor = seq
        if state.status != "running":
            yield ServerSentEvent(event="result", data=state)
            return
        if prepared.worker and not prepared.worker.done():
            await asyncio.wait([prepared.worker], timeout=0.12)
        else:
            await asyncio.sleep(0.2)


async def message_turn(db: DbSession, conversation_id: UUID, message_id: UUID, *, lock=False) -> Turn:
    query = select(Turn).where(Turn.conversation_id == conversation_id, Turn.client_message_id == message_id)
    row = await db.scalar(query.with_for_update() if lock else query)
    if row is None:
        raise ApiError(404, "turn_not_found", "此消息尚未提交到服务器。")
    return row


@router.get("/conversations/{conversation_id}/turns/{message_id}")
async def get_turn(conversation_id: UUID, message_id: UUID, db: DbSession, account: Member) -> TurnOut:
    await owned_conversation(db, account, conversation_id)
    return turn_out(await message_turn(db, conversation_id, message_id))


@router.get("/conversations/{conversation_id}/turns/{message_id}/citation")
async def get_citation(
    conversation_id: UUID, message_id: UUID, db: DbSession, account: Member,
    source_id: Annotated[str, Query(min_length=1, max_length=240)],
) -> Citation:
    await owned_conversation(db, account, conversation_id)
    turn = await message_turn(db, conversation_id, message_id)
    if turn.status == "complete":
        for item in (turn.reply or {}).get("citations", []):
            if item["id"] == source_id:
                citation = Citation.model_validate(item)
                if citation.report_id is not None:
                    await own_report(citation.report_id, db, account)
                elif reading_id := citation_reading_id(item):
                    await owned_reading(db, account, UUID(reading_id))
                return citation
    raise ApiError(404, "citation_not_found", "找不到这条消息的原始依据。")


@router.put("/conversations/{conversation_id}/turns/{message_id}/stop")
async def stop_turn(
    request: Request, conversation_id: UUID, message_id: UUID, payload: TurnStop,
    db: DbSession, account: Member,
) -> TurnOut:
    await lock_account(db, account.id)
    conversation = await owned_conversation(db, account, conversation_id, lock=True)
    row = await message_turn(db, conversation_id, message_id, lock=True)
    if row.attempt_id != payload.attempt_id:
        raise ApiError(409, "turn_attempt_changed", "该消息已开始新一次生成，请刷新状态后再操作。")
    if row.status == "running":
        row.status = "stopped"
        row.error_code = "interrupted"
        row.updated_at = conversation.updated_at = utc_now()
        await settle(db, account.id, turn_quota_kind(row), "turn:" + row.id.hex, row.attempt_id,
                     delivered=False, outcome="interrupted", now=row.updated_at)
        await db.commit()
        if worker := request.app.state.ai_workers.get(payload.attempt_id):
            worker.cancel()
    return turn_out(row)
