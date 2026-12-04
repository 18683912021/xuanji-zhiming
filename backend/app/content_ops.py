from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import JSON, ForeignKey, Index, String, func, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.orm import Mapped, mapped_column

from app.accounts.auth import Member
from app.accounts.models import Account
from app.core.db import Base, DbSession, UTCDateTime, utc_now
from app.core.errors import ApiError

type Channel = Literal['home', 'fortune', 'atlas', 'report']
type Surface = Literal['all', 'h5', 'mp-weixin']
type Task = Literal['today', 'tarot', 'natal']
type Stage = Literal['exposure', 'action', 'result', 'profile_exit', 'recovery', 'failure', 'return']
Key = Annotated[str, StringConstraints(pattern=r'^[a-z0-9][a-z0-9.-]{0,79}$')]
Client = Literal['h5', 'mp-weixin']


class ContentRevision(Base):
    __tablename__ = 'content_revisions'
    __table_args__ = (Index('ix_content_live', 'channel', 'content_key', 'platform', 'effective_at'),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    channel: Mapped[str] = mapped_column(String(12))
    content_key: Mapped[str] = mapped_column(String(80))
    platform: Mapped[str] = mapped_column(String(12))
    payload: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    created_by: Mapped[UUID | None] = mapped_column(ForeignKey('accounts.id', ondelete='SET NULL'))
    publisher: Mapped[UUID | None] = mapped_column(ForeignKey('accounts.id', ondelete='SET NULL'))
    rollback_of: Mapped[int | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    effective_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class HomeTaskEvent(Base):
    __tablename__ = 'home_task_events'
    __table_args__ = (Index('ix_home_task_time', 'received_at', 'platform'),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    journey: Mapped[UUID] = mapped_column()
    platform: Mapped[str] = mapped_column(String(12))
    task: Mapped[str] = mapped_column(String(12))
    stage: Mapped[str] = mapped_column(String(16))
    elapsed_ms: Mapped[int] = mapped_column()
    received_at: Mapped[datetime] = mapped_column(UTCDateTime())


class PublishedCopy(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=80)
    text: str = Field(default='', max_length=2000)
    source: str = Field(min_length=1, max_length=180)
    rule_version: str = Field(default='', max_length=80)
    asset_version: str = Field(default='', max_length=80)


class DraftInput(PublishedCopy):
    platform: Surface = 'all'


class PublishInput(BaseModel):
    model_config = ConfigDict(extra='forbid')

    effective_at: AwareDatetime | None = None


class TaskEventInput(BaseModel):
    model_config = ConfigDict(extra='forbid')

    id: UUID
    journey: UUID
    platform: Client
    task: Task
    stage: Stage
    elapsed_ms: int = Field(ge=0, le=1_800_000, strict=True)


def uncached(response: Response) -> None:
    response.headers['Cache-Control'] = 'no-store'


def content_editor(account: Member, request: Request) -> Account:
    settings = request.app.state.settings
    if not ((account.is_development_admin and settings.development_admin_enabled)
            or account.id in settings.content_editor_account_ids):
        raise ApiError(403, 'content_editor_required', '当前账号没有内容运营权限。')
    return account


Editor = Annotated[Account, Depends(content_editor)]
router = APIRouter(prefix='/content', tags=['内容运营'], dependencies=[Depends(uncached)])


def document(row: ContentRevision) -> dict:
    return {'revision': row.id, 'channel': row.channel, 'key': row.content_key, 'platform': row.platform,
            'content': row.payload, 'published_at': row.published_at, 'effective_at': row.effective_at,
            'rollback_of': row.rollback_of}


def audit_document(row: ContentRevision) -> dict:
    return {**document(row), 'created_at': row.created_at, 'created_by': row.created_by, 'publisher': row.publisher}


def scope(channel: Channel, key: str):
    return select(ContentRevision).where(ContentRevision.channel == channel, ContentRevision.content_key == key)


async def revision_for(db: DbSession, revision: int, *, lock: bool = False) -> ContentRevision:
    row = await db.get(ContentRevision, revision, with_for_update=lock)
    if row is None:
        raise ApiError(404, 'content_revision_missing', '该内容版次不存在。')
    return row


@router.get('/placements/{channel}/{key}')
async def placement(channel: Channel, key: Key, db: DbSession, platform: Client = 'h5',
                    revision: Annotated[int | None, Query(ge=1)] = None) -> dict:
    row = await current_placement(db, channel, key, platform, revision=revision)
    return {'item': document(row) if row is not None else None}


async def current_placement(db: DbSession, channel: Channel, key: str, platform: Client,
                            *, revision: int | None = None) -> ContentRevision | None:
    query = scope(channel, key).where(ContentRevision.platform.in_(['all', platform]),
                                     ContentRevision.effective_at <= utc_now())
    if revision is not None:
        query = query.where(ContentRevision.id == revision)
    query = query.order_by(ContentRevision.effective_at.desc(), ContentRevision.id.desc()).limit(1)
    row = await db.scalar(query)
    return row if row is not None and row.payload is not None else None


@router.get('/placements/{channel}')
async def placements(channel: Channel, db: DbSession, key: Annotated[list[Key], Query(min_length=1, max_length=40)],
                     platform: Client = 'h5') -> dict:
    content = ContentRevision
    ranked = select(content.id, func.row_number().over(
        partition_by=content.content_key, order_by=(content.effective_at.desc(), content.id.desc()),
    ).label('position')).where(content.channel == channel, content.content_key.in_(key),
                               content.platform.in_(['all', platform]), content.effective_at <= utc_now()).subquery()
    result = await db.scalars(select(content).join(ranked, content.id == ranked.c.id).where(ranked.c.position == 1))
    return {'items': {row.content_key: document(row) for row in result if row.payload is not None}}


@router.post('/drafts/{channel}/{key}', status_code=201)
async def draft(channel: Channel, key: Key, payload: DraftInput, editor: Editor, db: DbSession) -> dict:
    row = ContentRevision(channel=channel, content_key=key, platform=payload.platform,
                          payload=payload.model_dump(exclude={'platform'}), created_by=editor.id, created_at=utc_now())
    db.add(row)
    await db.commit()
    return audit_document(row)


@router.get('/history/{channel}/{key}')
async def history(channel: Channel, key: Key, editor: Editor, db: DbSession,
                  offset: Annotated[int, Query(ge=0)] = 0) -> list[dict]:
    rows = await db.scalars(scope(channel, key).order_by(ContentRevision.id.desc()).offset(offset).limit(30))
    return [audit_document(row) for row in rows]


@router.get('/revisions/{revision}/preview')
async def preview(revision: int, editor: Editor, db: DbSession) -> dict:
    return audit_document(await revision_for(db, revision))


@router.put('/revisions/{revision}/publish')
async def publish(revision: int, payload: PublishInput, editor: Editor, db: DbSession) -> dict:
    row = await revision_for(db, revision, lock=True)
    now = utc_now()
    if row.published_at is None:
        row.publisher, row.published_at = editor.id, now
        row.effective_at = max(now, payload.effective_at or now)
        await db.commit()
    elif payload.effective_at is not None and payload.effective_at != row.effective_at:
        raise ApiError(409, 'content_already_published', '该版次已发布，请创建新修订。')
    return audit_document(row)


@router.post('/revisions/{revision}/{operation}', status_code=201)
async def replace_publication(revision: int, operation: Literal['withdraw', 'rollback'], editor: Editor, db: DbSession) -> dict:
    target = await revision_for(db, revision)
    now = utc_now()
    if not target.effective_at or target.effective_at > now or target.payload is None:
        raise ApiError(409, 'content_inactive_revision', '请选择已经生效的内容版次。')
    row = ContentRevision(channel=target.channel, content_key=target.content_key, platform=target.platform,
                          payload=target.payload if operation == 'rollback' else None,
                          created_by=editor.id, publisher=editor.id, created_at=now, published_at=now,
                          effective_at=now, rollback_of=target.id)
    db.add(row)
    await db.commit()
    return audit_document(row)


@router.post('/home-events', status_code=204)
async def record_event(payload: TaskEventInput, db: DbSession) -> Response:
    if payload.stage == 'exposure' and payload.elapsed_ms != 0:
        raise ApiError(422, 'invalid_home_event', '入口曝光的耗时应为零。')
    statement = insert(HomeTaskEvent).values(**payload.model_dump(), received_at=utc_now())
    await db.execute(statement.on_duplicate_key_update(id=HomeTaskEvent.id))
    await db.commit()
    return Response(status_code=204, headers={'Cache-Control': 'no-store'})


@router.get('/home-events/summary')
async def event_summary(editor: Editor, db: DbSession, days: Annotated[int, Query(ge=1, le=30)] = 7) -> dict:
    event = HomeTaskEvent
    cutoff = utc_now() - timedelta(days=days)
    rows = (await db.execute(select(event.task, event.stage, func.count(func.distinct(event.journey)), func.count())
                            .where(event.received_at >= cutoff).group_by(event.task, event.stage))).all()
    grouped = {(task, stage): (journeys, count) for task, stage, journeys, count in rows}
    first_result = (select(event.task.label('task'), event.journey, func.min(event.elapsed_ms).label('elapsed'))
                    .where(event.stage == 'result', event.received_at >= cutoff).group_by(event.task, event.journey).subquery())
    averages = dict((await db.execute(select(first_result.c.task, func.avg(first_result.c.elapsed))
                                      .group_by(first_result.c.task))).all())
    stages = ('exposure', 'action', 'result', 'profile_exit', 'recovery', 'failure', 'return')
    items = []
    for task in ('today', 'tarot', 'natal'):
        counts = {stage: grouped.get((task, stage), (0, 0))[0] for stage in stages}
        rate = round(counts['result'] / counts['action'], 4) if counts['action'] else None
        items.append({'task': task, 'journeys': counts, 'completion_rate': rate,
                      'average_result_ms': round(float(averages[task])) if task in averages else None,
                      'returns': grouped.get((task, 'return'), (0, 0))[1]})
    return {'days': days, 'items': items}
