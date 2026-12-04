from datetime import datetime
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import case, delete, exists, func, or_, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.orm import aliased

from app.accounts.auth import Member, OptionalIdentity
from app.accounts.avatars import avatar_row
from app.accounts.models import WishWallEntry
from app.community.access import lock_accounts, profile_card, public_row, viewer_id, visible_profile
from app.community.models import (
    CommunityPost,
    CommunityProfile,
    CommunityReaction,
    CommunityRelation,
    CommunityReport,
)
from app.community.publications import (
    ACTIVE_PUBLICATION_STATES, PublicationReview, ReviewPublication, before_row, can_review, no_store, require_reviewer,
)
from app.community.schemas import (
    OwnProfile,
    PostInput,
    PostOut,
    ProfileCard,
    ProfileSettings,
    PublicProfile,
    ReportInput,
    ReportOut,
    ReportStatus,
    ReviewInput,
    ReviewRow,
)
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.social.access import apply_block, block_target
from app.social.inbox import put_notice, remove_notice

router = APIRouter(prefix="/community", tags=["社区"])
type Limit = Annotated[int, Query(ge=1, le=60)]
type Offset = Annotated[int, Query(ge=0, le=10000)]


async def profile_owner(db: DbSession, account: Member) -> OwnProfile:
    row = await db.get(CommunityProfile, account.id)
    avatar = (await avatar_row(db, account.id)).reference(private=True)
    if not row:
        return OwnProfile(account_id=account.id, avatar=avatar)
    return OwnProfile(account_id=account.id, suspended=row.suspended, **{**row.settings, "avatar": avatar})


@router.get("/me/profile")
async def read_settings(db: DbSession, account: Member, response: Response) -> OwnProfile:
    no_store(response)
    return await profile_owner(db, account)


@router.put("/me/profile")
async def put_settings(payload: ProfileSettings, db: DbSession, account: Member) -> OwnProfile:
    await lock_accounts(db, account.id)
    row = await db.get(CommunityProfile, account.id, with_for_update=True)
    if row is None:
        row = CommunityProfile(account_id=account.id, settings={})
        db.add(row)
    settings = payload.model_dump()
    for field in ("gender", "show_gender"):
        if field not in payload.model_fields_set and field in row.settings:
            settings[field] = row.settings[field]
    # Earlier clients edit the legacy symbol here. A modern avatar is versioned independently.
    avatar = await avatar_row(db, account.id)
    if avatar.version == 0 and "avatar" in payload.model_fields_set:
        avatar.asset = avatar.legacy_id = payload.avatar
        db.add(avatar)
    settings["avatar"] = avatar.legacy_id
    row.settings = settings
    row.enabled = payload.enabled
    row.birthday = payload.birthday if payload.show_birthday else None
    row.sign = payload.sign if payload.show_sign else None
    row.updated_at = utc_now()
    await db.commit()
    return await profile_owner(db, account)


@router.get("/profiles/{subject}", response_model_exclude_none=True)
async def profile(subject: UUID, db: DbSession, current: OptionalIdentity, response: Response) -> PublicProfile:
    no_store(response)
    viewer = viewer_id(current)
    row = await public_row(db, subject, viewer)
    counts = []
    peer = aliased(CommunityRelation)
    for source, target in ((peer.actor_id, peer.target_id), (peer.target_id, peer.actor_id)):
        count = await db.scalar(select(func.count()).select_from(peer).join(
            CommunityProfile, CommunityProfile.account_id == target,
        ).where(source == subject, peer.kind == "follow", visible_profile(viewer)))
        counts.append(count or 0)
    following = viewer is not None and await db.get(CommunityRelation, (viewer, subject, "follow")) is not None
    return PublicProfile(**profile_card(row).model_dump(), owner=viewer == subject,
                         following=following, following_count=counts[0], followers_count=counts[1])


@router.get("/me/relations", response_model_exclude_none=True)
async def relations(
    db: DbSession, account: Member, response: Response,
    kind: Literal["following", "followers", "mutual", "blocks"] = "following", limit: Limit = 20,
    offset: Offset = 0, anchor: UUID | None = None,
) -> list[ProfileCard]:
    no_store(response)
    peer = aliased(CommunityRelation)
    target = peer.actor_id if kind == "followers" else peer.target_id
    query = select(target, CommunityProfile, peer.block_alias, peer.created_at).select_from(peer).outerjoin(
        CommunityProfile, CommunityProfile.account_id == target,
    ).where(
        (peer.target_id if kind == "followers" else peer.actor_id) == account.id,
        peer.kind == ("block" if kind == "blocks" else "follow"),
    )
    if kind != "blocks":
        query = query.where(visible_profile(account.id))
    if kind == "mutual":
        query = query.where(exists().where(CommunityRelation.actor_id == target, CommunityRelation.target_id == account.id,
                                          CommunityRelation.kind == "follow"))
    origin = (await db.execute(query.where(target == anchor))).one_or_none() if anchor and kind != "blocks" else None
    if origin:
        query = query.where(or_(peer.created_at < origin[3], (peer.created_at == origin[3]) & (target >= origin[0])))
    rows = await db.execute(query.order_by(peer.created_at.desc(), target).limit(limit).offset(offset))
    return [
        ProfileCard(id=alias, nickname="匿名星友") if alias else profile_card(row) if row else ProfileCard(id=identifier)
        for identifier, row, alias, _ in rows
    ]


@router.put("/me/relations/{target}/{kind}", status_code=204)
async def add_relation(target: UUID, kind: Literal["follow", "block"], db: DbSession, account: Member):
    if account.id == target:
        raise ApiError(422, "self_relation", "这个操作仅适用于其他用户。")
    await lock_accounts(db, account.id, target)
    if kind == "follow":
        await public_row(db, account.id, account.id)
    if kind != "block" or not await db.get(CommunityRelation, (account.id, target, "block")):
        await public_row(db, target, account.id)
    if kind == "block":
        await apply_block(db, account.id, target)
    else:
        statement = insert(CommunityRelation).values(actor_id=account.id, target_id=target, kind=kind)
        await db.execute(statement.on_duplicate_key_update(kind=CommunityRelation.kind))
        await put_notice(db, target, "interaction", "community_profile", account.id, "有用户关注了你",
                         "可查看对方公开主页。", actor_id=account.id)
    await db.commit()


@router.delete("/me/relations/{target}/{kind}", status_code=204)
async def remove_relation(target: UUID, kind: Literal["follow", "block"], db: DbSession, account: Member):
    if kind == "block":
        target = await block_target(db, account.id, target)
    await lock_accounts(db, account.id, target)
    if kind == "follow":
        await remove_notice(db, target, "community_profile", account.id, actor_id=account.id)
    await db.execute(delete(CommunityRelation).where(
        CommunityRelation.actor_id == account.id, CommunityRelation.target_id == target, CommunityRelation.kind == kind,
    ))
    await db.commit()


def post_query(viewer: UUID | None, *, private=False):
    likes = select(func.count()).select_from(CommunityReaction).where(CommunityReaction.post_id == CommunityPost.id).scalar_subquery()
    liked = exists().where(CommunityReaction.post_id == CommunityPost.id, CommunityReaction.account_id == viewer)
    query = select(CommunityPost, CommunityProfile, likes, liked).join(
        CommunityProfile, CommunityProfile.account_id == CommunityPost.account_id,
    )
    if private:
        return query.where(CommunityPost.account_id == viewer)
    return query.where(CommunityPost.status == "published", visible_profile(viewer))


def post_out(row, viewer: UUID | None) -> PostOut:
    post, author, likes, liked = row
    return PostOut(id=post.id, author=profile_card(author), body=post.body, status=post.status,
                   created_at=post.created_at, updated_at=post.updated_at, owner=post.account_id == viewer,
                   likes=likes, liked=liked)


@router.get("/posts", response_model_exclude_none=True)
async def feed(
    db: DbSession, current: OptionalIdentity, response: Response, author: UUID | None = None,
    scope: Literal["all", "following", "mine"] = "all", limit: Limit = 20, offset: Offset = 0,
    before_at: datetime | None = None, before_id: UUID | None = None, anchor: UUID | None = None,
) -> list[PostOut]:
    no_store(response)
    viewer = viewer_id(current)
    if scope != "all" and viewer is None:
        raise ApiError(401, "community_login_required", "登录后可查看此列表。")
    query = post_query(viewer, private=scope == "mine")
    if author:
        query = query.where(CommunityPost.account_id == author)
    if scope == "following":
        query = query.where(exists().where(
            CommunityRelation.actor_id == viewer, CommunityRelation.target_id == CommunityPost.account_id,
            CommunityRelation.kind == "follow",
        ))
    origin = await db.scalar(query.where(CommunityPost.id == anchor)) if anchor and before_at is None and before_id is None else None
    boundary = before_row(CommunityPost, origin.created_at, origin.id) if origin else before_row(CommunityPost, before_at, before_id)
    query = query.where(or_(CommunityPost.id == origin.id, boundary) if origin else boundary)
    rows = await db.execute(query.order_by(CommunityPost.created_at.desc(), CommunityPost.id.desc())
                            .limit(limit).offset(offset))
    return [post_out(row, viewer) for row in rows]


@router.get("/posts/{post_id}", response_model_exclude_none=True)
async def read_post(post_id: UUID, db: DbSession, current: OptionalIdentity, response: Response) -> PostOut:
    no_store(response)
    viewer = viewer_id(current)
    row = (await db.execute(post_query(viewer, private=viewer is not None).where(
        CommunityPost.id == post_id,
    ))).one_or_none()
    if row is None and viewer is not None:
        row = (await db.execute(post_query(viewer).where(CommunityPost.id == post_id))).one_or_none()
    if row is None:
        raise ApiError(404, "community_post_unavailable", "此动态当前不可访问。")
    return post_out(row, viewer)


async def owned_post(db: DbSession, account: Member, post_id: UUID) -> CommunityPost:
    item = await db.scalar(select(CommunityPost).where(
        CommunityPost.id == post_id, CommunityPost.account_id == account.id,
    ).with_for_update())
    if item is None:
        raise ApiError(404, "community_post_unavailable", "此动态当前不可访问。")
    return item


@router.post("/posts/{post_id}", status_code=201, response_model_exclude_none=True)
async def create_post(post_id: UUID, payload: PostInput, db: DbSession, account: Member) -> PostOut:
    await lock_accounts(db, account.id)
    author = await public_row(db, account.id, account.id)
    digest = sha256(payload.body.encode()).hexdigest()
    await db.execute(insert(CommunityPost).values(id=post_id, account_id=account.id, body=payload.body,
                                                status="pending", original_digest=digest)
                     .on_duplicate_key_update(id=CommunityPost.id))
    item = await owned_post(db, account, post_id)
    if digest != item.original_digest:
        raise ApiError(409, "community_post_retry_conflict", "此发布编号已用于另一条动态。")
    await db.commit()
    return post_out((item, author, 0, False), account.id)


@router.put("/posts/{post_id}", status_code=204)
async def edit_post(post_id: UUID, payload: PostInput, db: DbSession, account: Member):
    await lock_accounts(db, account.id)
    item = await owned_post(db, account, post_id)
    if item.status == "withdrawn":
        raise ApiError(409, "community_post_closed", "这条动态已撤回，请另写一条。")
    if payload.body != item.body or item.status == "removed":
        item.body, item.status, item.updated_at = payload.body, "pending", utc_now()
    await db.commit()


@router.delete("/posts/{post_id}", status_code=204)
async def withdraw_post(post_id: UUID, db: DbSession, account: Member):
    await lock_accounts(db, account.id)
    item = await owned_post(db, account, post_id)
    if item.status in ACTIVE_PUBLICATION_STATES:
        item.status, item.updated_at = "withdrawn", utc_now()
    await db.commit()


@router.put("/posts/{post_id}/reaction", status_code=204)
async def like_post(post_id: UUID, db: DbSession, account: Member):
    row = (await db.execute(post_query(account.id).where(CommunityPost.id == post_id))).one_or_none()
    if row is None:
        raise ApiError(404, "community_post_unavailable", "此动态当前不可访问。")
    statement = insert(CommunityReaction).values(post_id=post_id, account_id=account.id)
    await db.execute(statement.on_duplicate_key_update(post_id=CommunityReaction.post_id))
    post = row[0]
    if post.account_id != account.id:
        await put_notice(db, post.account_id, "interaction", "community_post", post.id, "你的动态收到点赞",
                         "可返回动态查看互动。", actor_id=account.id)
    await db.commit()


@router.delete("/posts/{post_id}/reaction", status_code=204)
async def unlike_post(post_id: UUID, db: DbSession, account: Member):
    await db.execute(delete(CommunityReaction).where(
        CommunityReaction.post_id == post_id, CommunityReaction.account_id == account.id,
    ))
    owner = await db.scalar(select(CommunityPost.account_id).where(CommunityPost.id == post_id))
    if owner:
        await remove_notice(db, owner, "community_post", post_id, actor_id=account.id)
    await db.commit()


@router.get("/me/reports", response_model_exclude_none=True)
async def report_history(db: DbSession, account: Member, response: Response, limit: Limit = 20, offset: Offset = 0) -> list[ReportOut]:
    no_store(response)
    rows = await db.scalars(select(CommunityReport).where(CommunityReport.reporter_id == account.id)
                            .order_by(CommunityReport.created_at.desc(), CommunityReport.id.desc()).limit(limit).offset(offset))
    return [ReportOut.model_validate(row) for row in rows]


@router.get("/me/reports/{report_id}", response_model_exclude_none=True)
async def report_receipt(report_id: UUID, db: DbSession, account: Member, response: Response) -> ReportOut:
    no_store(response)
    row = await db.scalar(select(CommunityReport).where(CommunityReport.id == report_id, CommunityReport.reporter_id == account.id))
    if row is None:
        raise ApiError(404, "community_report_missing", "举报记录不存在。")
    return ReportOut.model_validate(row)


@router.post("/me/reports", status_code=201, response_model_exclude_none=True)
async def submit_report(payload: ReportInput, db: DbSession, account: Member) -> ReportOut:
    query = select(CommunityReport).where(
        CommunityReport.reporter_id == account.id, CommunityReport.target_kind == payload.target_kind,
        CommunityReport.target_id == payload.target_id,
    )
    if prior := await db.scalar(query):
        return ReportOut.model_validate(prior)
    if payload.target_kind == "profile":
        target = await public_row(db, payload.target_id, account.id)
        subject, evidence = target.account_id, profile_card(target).model_dump(mode="json", exclude_none=True)
    else:
        row = (await db.execute(post_query(account.id).where(CommunityPost.id == payload.target_id))).one_or_none()
        if row is None:
            raise ApiError(404, "community_post_unavailable", "此动态当前不可访问。")
        post, author, _, _ = row
        subject, evidence = post.account_id, {
            "author": profile_card(author).model_dump(mode="json", include={"nickname"}, exclude_none=True),
            "body": post.body,
        }
    if subject == account.id:
        raise ApiError(422, "community_self_report", "请选择其他用户的公开内容。")
    await db.execute(insert(CommunityReport).values(
        reporter_id=account.id, target_account=subject, evidence=evidence, status="received", **payload.model_dump(),
    ).on_duplicate_key_update(id=CommunityReport.id))
    result = ReportOut.model_validate((await db.scalars(query)).one())
    await db.commit()
    return result


@router.get("/me/permissions")
async def permissions(account: Member, request: Request, response: Response) -> dict[str, bool]:
    no_store(response)
    return {"can_review": can_review(account, request)}


def publication_model(channel: Literal["wish", "post"]):
    return WishWallEntry if channel == "wish" else CommunityPost


def review_publication_data(item) -> ReviewPublication:
    return ReviewPublication(id=item.id, body=item.excerpt if isinstance(item, WishWallEntry) else item.body,
                             status=item.status, created_at=item.created_at, updated_at=item.updated_at)


@router.get("/moderation/publications/{channel}")
async def publication_queue(channel: Literal["wish", "post"], db: DbSession, account: Member, request: Request,
                            response: Response, limit: Limit = 20, offset: Offset = 0) -> list[ReviewPublication]:
    no_store(response)
    require_reviewer(account, request)
    model = publication_model(channel)
    items = await db.scalars(select(model).where(model.status == "pending", model.account_id != account.id)
                             .order_by(model.created_at, model.id).limit(limit).offset(offset))
    return [review_publication_data(item) for item in items]


@router.put("/moderation/publications/{channel}/{identifier}")
async def decide_publication(channel: Literal["wish", "post"], identifier: UUID, payload: PublicationReview,
                             db: DbSession, account: Member, request: Request, response: Response) -> ReviewPublication:
    no_store(response)
    require_reviewer(account, request)
    model = publication_model(channel)
    owner = await db.scalar(select(model.account_id).where(model.id == identifier, model.account_id != account.id))
    if owner is None:
        raise ApiError(404, "community_publication_missing", "该发布申请不可访问。")
    await lock_accounts(db, owner)
    item = await db.get(model, identifier, with_for_update=True, populate_existing=True)
    if not item:
        raise ApiError(404, "community_publication_missing", "该发布申请不可访问。")
    target = "published" if payload.decision == "approve" else "removed"
    if item.status == "pending":
        if item.updated_at != payload.expected_updated_at:
            raise ApiError(409, "community_publication_changed", "正文已更新，请重新读取本次审核内容。")
        item.status, item.updated_at = target, utc_now()
    elif item.status != target:
        raise ApiError(409, "community_publication_closed", "发布状态已变化，请重新读取。")
    await db.commit()
    return review_publication_data(item)


def reviewable_reports(reviewer: UUID):
    return select(CommunityReport).where(CommunityReport.reporter_id != reviewer, CommunityReport.target_account != reviewer)


@router.get("/moderation/reports", response_model_exclude_none=True)
async def review_queue(
    db: DbSession, account: Member, request: Request, response: Response, status: ReportStatus | None = None,
    target_kind: Literal["profile", "post", "chat"] | None = None,
    include_evidence: bool = True,
    limit: Limit = 30, offset: Offset = 0,
) -> list[ReviewRow]:
    no_store(response)
    require_reviewer(account, request)
    query = reviewable_reports(account.id)
    if status is not None:
        query = query.where(CommunityReport.status == status)
    if target_kind is not None:
        query = query.where(CommunityReport.target_kind == target_kind)
    priority = case((CommunityReport.status == "received", 0), (CommunityReport.status == "reviewing", 1), else_=2)
    rows = await db.scalars(query.order_by(priority, CommunityReport.created_at.desc(), CommunityReport.id.desc())
                            .limit(limit).offset(offset))
    return [ReviewRow.model_validate(row) if include_evidence else ReviewRow(
        **ReportOut.model_validate(row).model_dump(), target_id=row.target_id, evidence={}, details="",
    ) for row in rows]


@router.get("/moderation/reports/{report_id}", response_model_exclude_none=True)
async def review_detail(report_id: UUID, db: DbSession, account: Member, request: Request, response: Response) -> ReviewRow:
    no_store(response)
    require_reviewer(account, request)
    row = await db.scalar(reviewable_reports(account.id).where(CommunityReport.id == report_id))
    if row is None:
        raise ApiError(404, "community_report_missing", "举报记录不存在。")
    return ReviewRow.model_validate(row)


@router.put("/moderation/reports/{report_id}", response_model_exclude_none=True)
async def review_report(report_id: UUID, payload: ReviewInput, db: DbSession, account: Member, request: Request) -> ReportOut:
    require_reviewer(account, request)
    row = await db.scalar(reviewable_reports(account.id).where(CommunityReport.id == report_id).with_for_update())
    if row is None:
        raise ApiError(404, "community_report_missing", "举报记录不存在。")
    if payload.action == "hide" and row.target_kind == "chat":
        raise ApiError(422, "community_review_action", "私聊举报可以记录处理结果或结案。")
    target_status = {"review": "reviewing", "hide": "resolved", "resolve": "resolved", "dismiss": "dismissed"}[payload.action]
    decision = {"hide": "hide", "resolve": "recorded", "dismiss": "no_action"}.get(payload.action)
    if row.status == target_status and row.decision == decision:
        return ReportOut.model_validate(row)
    if row.status in ("resolved", "dismissed"):
        raise ApiError(409, "community_review_closed", "这条举报已处理。")
    outcome = {"review": "进入审核", "hide": "隐藏相关内容", "resolve": "记录处理结果", "dismiss": "结束审核"}[payload.action]
    if payload.action == "hide":
        await lock_accounts(db, row.target_account)
        if row.target_kind == "profile":
            target = await db.get(CommunityProfile, row.target_id, with_for_update=True)
            if target:
                target.suspended = True
            else:
                outcome = "主页已经不可访问"
        else:
            post = await db.get(CommunityPost, row.target_id, with_for_update=True)
            if post and post.status == "published":
                post.status, post.updated_at = "removed", utc_now()
            else:
                outcome = "动态已撤回或隐藏"
    now = utc_now()
    row.review_log = [*(row.review_log or []), {
        "operator_id": str(account.id), "action": payload.action, "reason": payload.reason or outcome,
        "status": target_status, "result": outcome, "at": now.isoformat(),
    }]
    row.status, row.decision, row.updated_at, row.reviewer_id = target_status, decision, now, account.id
    await db.commit()
    return ReportOut.model_validate(row)
