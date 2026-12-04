from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import Request, Response
from pydantic import BaseModel
from sqlalchemy import and_, or_

from app.accounts.auth import Member, is_administrator
from app.core.errors import ApiError

type PublicationStatus = Literal["pending", "published", "withdrawn", "removed"]
ACTIVE_PUBLICATION_STATES = ("pending", "published")


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


def can_review(account: Member, request: Request) -> bool:
    settings = request.app.state.settings
    return is_administrator(account, settings) or account.id in settings.community_reviewer_ids


def require_reviewer(account: Member, request: Request) -> None:
    if not can_review(account, request):
        raise ApiError(403, "community_review_forbidden", "当前账号无审核权限。")


def before_row(model, before_at: datetime | None, before_id: UUID | None):
    if (before_at is None) != (before_id is None):
        raise ApiError(422, "invalid_feed_cursor", "请使用完整的列表游标。")
    if before_at is None:
        return True
    return or_(model.created_at < before_at, and_(model.created_at == before_at, model.id < before_id))


class PublicationReview(BaseModel):
    decision: Literal["approve", "reject"]
    expected_updated_at: datetime


class ReviewPublication(BaseModel):
    id: UUID
    body: str
    created_at: datetime
    updated_at: datetime
    status: PublicationStatus
