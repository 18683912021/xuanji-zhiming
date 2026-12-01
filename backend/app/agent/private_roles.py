from uuid import UUID

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert

from app.accounts.auth import Member
from app.agent.models import PrivateRole
from app.agent.schemas import PrivateRoleProfile, PrivateRoleSnapshot
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.readings.router import RequestKey

router = APIRouter(prefix="/private-roles")


def snapshot(row: PrivateRole) -> PrivateRoleSnapshot:
    return PrivateRoleSnapshot(**row.profile, id=row.id, version=row.version)


async def owned_role(role_id: UUID, db: DbSession, account: Member, *, lock=False) -> PrivateRole:
    query = select(PrivateRole).where(PrivateRole.id == role_id, PrivateRole.account_id == account.id)
    if lock:
        query = query.with_for_update()
    row = await db.scalar(query)
    if row is None:
        raise ApiError(404, "private_role_not_found", "私有角色不存在或已删除。")
    return row


@router.get("")
async def list_private_roles(db: DbSession, account: Member) -> list[PrivateRoleSnapshot]:
    rows = await db.scalars(
        select(PrivateRole).where(PrivateRole.account_id == account.id)
        .order_by(PrivateRole.updated_at.desc(), PrivateRole.id)
    )
    return [snapshot(row) for row in rows]


@router.post("", status_code=201)
async def create_private_role(
    payload: PrivateRoleProfile, key: RequestKey, db: DbSession, account: Member
) -> PrivateRoleSnapshot:
    profile = payload.model_dump()
    await db.execute(insert(PrivateRole).values(
        account_id=account.id, profile=profile, version=1, creation_key=key,
    ).on_duplicate_key_update(id=PrivateRole.id))
    row = (await db.scalars(select(PrivateRole).where(
        PrivateRole.account_id == account.id, PrivateRole.creation_key == key,
    ))).one()
    if row.version == 1 and row.profile != profile:
        raise ApiError(409, "idempotency_conflict", "该请求编号已用于其他角色资料。")
    await db.commit()
    return snapshot(row)


@router.put("/{role_id}")
async def update_private_role(
    role_id: UUID, payload: PrivateRoleProfile, db: DbSession, account: Member, version: int | None = None
) -> PrivateRoleSnapshot:
    row = await owned_role(role_id, db, account, lock=True)
    profile = payload.model_dump()
    if row.profile != profile:
        if version is not None and row.version != version:
            raise ApiError(409, "private_role_version_changed", "此角色已有更新。请重新读取角色后再保存。")
        row.profile = profile
        row.version += 1
        row.updated_at = utc_now()
    await db.commit()
    return snapshot(row)


@router.delete("/{role_id}", status_code=204)
async def delete_private_role(role_id: UUID, db: DbSession, account: Member):
    await db.delete(await owned_role(role_id, db, account, lock=True))
    await db.commit()
