from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from anyio import CapacityLimiter, to_thread
from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.accounts.auth import Member, OptionalIdentity
from app.accounts.avatar_images import MAX_BYTES, make_thumbnails
from app.accounts.models import AccountAvatar, AvatarSave
from app.benefits.quota import lock_account
from app.community.access import viewer_id, visible_profile
from app.community.models import CommunityProfile
from app.core.db import DbSession
from app.core.errors import ApiError

router = APIRouter(tags=["头像"])
PORTRAITS = Path(__file__).resolve().parents[1] / "data/avatars/v1"
SYSTEM_IDS = frozenset(f"P{i:02d}" for i in range(1, 35))
image_slots = CapacityLimiter(1)
SYMBOLS = {"moon", "star", "sun", "seal", "lotus"}


class AvatarOut(BaseModel):
    kind: str
    avatar: str
    legacy_id: str
    version: int


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    expected_version: Annotated[int, Field(ge=0)]
    kind: Literal["system", "restore"]
    system_id: str | None = None


@router.get("/avatars/system/v1/{size}/{asset}.jpg")
async def system_image(size: int, asset: str):
    if size not in (96, 192) or asset not in SYSTEM_IDS:
        raise ApiError(404, "portrait_missing", "系统头像不存在。")
    return FileResponse(PORTRAITS / str(size) / f"{asset}.jpg", media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.get("/me/avatar")
async def my_avatar(db: DbSession, account: Member, response: Response) -> AvatarOut:
    response.headers["Cache-Control"] = "private, no-store"
    return projection(await avatar_row(db, account.id))


async def avatar_row(db: DbSession, owner: UUID) -> AccountAvatar:
    row = await db.get(AccountAvatar, owner)
    if row is not None:
        return row
    settings = await db.scalar(select(CommunityProfile.settings).where(CommunityProfile.account_id == owner))
    symbol = (settings or {}).get("avatar", "star")
    if symbol not in SYMBOLS:
        symbol = "star"
    return AccountAvatar(account_id=owner, kind="legacy", asset=symbol, legacy_id=symbol, version=0)


def projection(row: AccountAvatar) -> AvatarOut:
    return AvatarOut(kind=row.kind, avatar=row.reference(private=True), legacy_id=row.legacy_id, version=row.version)


async def begin_save(db: DbSession, owner: UUID, request_id: UUID, version: int, digest: str):
    await lock_account(db, owner)
    row = await avatar_row(db, owner)
    receipt = await db.get(AvatarSave, (owner, request_id))
    if receipt:
        if receipt.digest != digest:
            raise ApiError(409, "avatar_request_conflict", "本次保存编号已用于其他图片，请重新选择。")
        return row, False
    if row.version != version:
        raise ApiError(409, "avatar_version_conflict", "头像已在另一处更新。请看过最新头像后再保存。")
    db.add(AvatarSave(account_id=owner, request_id=request_id, digest=digest))
    db.add(row)
    return row, True


@router.put("/me/avatar")
async def select_avatar(payload: Selection, db: DbSession, account: Member) -> AvatarOut:
    if payload.kind == "system" and payload.system_id not in SYSTEM_IDS:
        raise ApiError(422, "portrait_missing", "请选择目录中的系统头像。")
    digest = sha256(payload.model_dump_json(exclude={"request_id"}).encode()).hexdigest()
    row, change = await begin_save(db, account.id, payload.request_id, payload.expected_version, digest)
    if change:
        row.kind = "system" if payload.kind == "system" else "legacy"
        row.asset = payload.system_id if payload.kind == "system" else row.legacy_id
        row.image96 = row.image192 = None
        row.version += 1
        await db.commit()
    return projection(row)


@router.put("/me/avatar/upload")
async def upload_avatar(
    request: Request, db: DbSession, account: Member, request_id: UUID,
    expected_version: Annotated[int, Query(ge=0)], zoom: Annotated[int, Query(ge=100, le=300)] = 100,
    x: Annotated[int, Query(ge=0, le=100)] = 50, y: Annotated[int, Query(ge=0, le=100)] = 50,
    turn: Annotated[int, Query(ge=0, le=3)] = 0,
) -> AvatarOut:
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BYTES:
            raise ApiError(413, "avatar_size", "单张图片最多 5 MiB，请缩小后再试。")
        body.extend(chunk)
    digest = sha256(f"upload/{expected_version}/{zoom}/{x}/{y}/{turn}/".encode())
    digest.update(body)
    thumbs = await to_thread.run_sync(make_thumbnails, bytes(body), zoom, x, y, turn, limiter=image_slots)
    row, change = await begin_save(db, account.id, request_id, expected_version, digest.hexdigest())
    if change:
        row.kind, row.asset = "upload", str(uuid4())
        row.image96, row.image192 = thumbs
        row.version += 1
        await db.commit()
    return projection(row)


@router.get("/avatars/{scope}/{subject}/{version}/{size}.jpg")
async def account_image(
    scope: Literal["private", "public"], subject: UUID, version: int, size: int,
    db: DbSession, current: OptionalIdentity,
):
    missing = ApiError(404, "avatar_unavailable", "头像当前不可访问。")
    viewer = viewer_id(current)
    if size not in (96, 192) or (scope == "private" and viewer != subject):
        raise missing
    column = AccountAvatar.image96 if size == 96 else AccountAvatar.image192
    query = select(column).where(AccountAvatar.account_id == subject, AccountAvatar.version == version,
                                 AccountAvatar.kind == "upload")
    if scope == "public":
        query = query.join(CommunityProfile, CommunityProfile.account_id == AccountAvatar.account_id).where(
            visible_profile(viewer), CommunityProfile.settings["show_avatar"].as_boolean().is_(True))
    data = await db.scalar(query)
    if not data:
        raise missing
    return Response(data, media_type="image/jpeg", headers={
        "Cache-Control": "private, no-store", "Vary": "Cookie, Authorization", "X-Content-Type-Options": "nosniff",
    })
