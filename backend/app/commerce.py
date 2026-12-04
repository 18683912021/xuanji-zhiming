from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.accounts.auth import OptionalIdentity
from app.accounts.models import Account
from app.commerce_catalog import CATALOG_VERSION, CATEGORIES, PRODUCTS, SAMPLE_ADDRESSES
from app.commerce_models import DemoAddress, DemoOrder
from app.core.config import Settings
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError


def private_response(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/commerce", tags=["体验商城"], dependencies=[Depends(private_response)])


def has_demo_access(settings: Settings, account: Account | None) -> bool:
    return (
        settings.environment != "production"
        and settings.commerce_demo_enabled
        and account is not None
        and not account.is_guest
        and (
            account.id in settings.commerce_demo_account_ids
            or (account.is_development_admin and settings.development_admin_enabled)
        )
    )


async def demo_account(request: Request, current: OptionalIdentity) -> Account:
    account = current[1] if current else None
    if account is None or not has_demo_access(request.app.state.settings, account):
        raise ApiError(403, "commerce_demo_unavailable", "当前账号没有内部演示权限。")
    return account


DemoMember = Annotated[Account, Depends(demo_account)]
type OrderStatus = Literal["pending", "confirmed", "cancelled", "after_sales"]
type OrderFilter = Literal["all", "active", "ended", "activity"]
TRANSITIONS = {"pending": {"confirmed", "cancelled"}, "confirmed": {"after_sales"}}


class AddressInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sample: Literal["north", "south", "west"]
    is_default: bool = False


class OrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str = Field(min_length=1, max_length=32)
    variant_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(ge=1, strict=True)
    address_id: UUID


class StatusInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: OrderStatus


@router.get("/availability")
async def availability(request: Request, current: OptionalIdentity) -> dict:
    settings = request.app.state.settings
    account = current[1] if current else None
    return {
        "catalog": settings.commerce_catalog_available,
        "benefits": settings.commerce_benefits_enabled,
        "demo_account_id": str(account.id) if account and has_demo_access(settings, account) else None,
    }


@router.get("/catalog")
async def catalog(request: Request, current: OptionalIdentity, mode: Literal["public", "demo"] = "public") -> dict:
    if mode == "demo":
        await demo_account(request, current)
    elif not request.app.state.settings.commerce_catalog_available:
        raise ApiError(404, "commerce_catalog_closed", "珍宝阁目录暂未开放。")
    return {"version": CATALOG_VERSION, "categories": CATEGORIES, "products": list(PRODUCTS.values())}


async def lock_account(db: DbSession, account_id: UUID) -> None:
    # Serialize address/default updates and order creation for the same owner.
    await db.scalar(select(Account.id).where(Account.id == account_id).with_for_update())


async def address_rows(db: DbSession, owner: UUID) -> list[DemoAddress]:
    return list(await db.scalars(
        select(DemoAddress)
        .where(DemoAddress.account_id == owner)
        .order_by(DemoAddress.created_at, DemoAddress.id)
    ))


def address_list(rows: list[DemoAddress]) -> dict:
    return {
        "items": [{"id": row.id, "sample": row.sample, "isDefault": row.is_default} for row in rows],
        "samples": [{"value": key, "label": value} for key, value in SAMPLE_ADDRESSES.items()],
    }


@router.get("/demo/addresses")
async def list_addresses(db: DbSession, account: DemoMember) -> dict:
    return address_list(await address_rows(db, account.id))


@router.put("/demo/addresses/{address_id}")
async def save_address(address_id: UUID, body: AddressInput, db: DbSession, account: DemoMember) -> dict:
    await lock_account(db, account.id)
    rows = await address_rows(db, account.id)
    if any(row.sample == body.sample and row.id != address_id for row in rows):
        raise ApiError(409, "commerce_address_duplicate", "此虚构地址已在地址簿。")
    row = next((row for row in rows if row.id == address_id), None)
    if row is None:
        row = DemoAddress(id=address_id, account_id=account.id, sample=body.sample, is_default=False)
        db.add(row)
        rows.append(row)
    else:
        row.sample = body.sample
    others = [other for other in rows if other.id != address_id]
    default = row if body.is_default or not others else next((other for other in others if other.is_default), others[0])
    for item in rows:
        item.is_default = item.id == default.id
    await db.commit()
    return address_list(rows)


@router.delete("/demo/addresses/{address_id}")
async def remove_address(address_id: UUID, db: DbSession, account: DemoMember) -> dict:
    await lock_account(db, account.id)
    rows = await address_rows(db, account.id)
    row = next((row for row in rows if row.id == address_id), None)
    if row:
        await db.delete(row)
        rows.remove(row)
        if row.is_default and rows:
            rows[0].is_default = True
        await db.commit()
    return address_list(rows)


def order_out(order: DemoOrder) -> dict:
    return {
        "id": order.id,
        "productId": order.product_id,
        "variantId": order.variant_id,
        "quantity": order.quantity,
        "createdAt": order.created_at,
        "status": order.status,
        "changes": order.changes,
        "source": "demo",
        **order.snapshot,
    }


@router.get("/demo/orders")
async def list_orders(
    db: DbSession,
    account: DemoMember,
    filter: OrderFilter = "all",
    limit: Annotated[int, Query(ge=1, le=60)] = 21,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[dict]:
    if filter == "activity":
        return []
    query = select(DemoOrder).where(DemoOrder.account_id == account.id)
    if filter == "active":
        query = query.where(DemoOrder.status.in_(("pending", "confirmed")))
    if filter == "ended":
        query = query.where(DemoOrder.status.in_(("cancelled", "after_sales")))
    rows = await db.scalars(query.order_by(DemoOrder.created_at.desc(), DemoOrder.id.desc()).offset(offset).limit(limit))
    return [order_out(row) for row in rows]


async def require_order(db: DbSession, account_id: UUID, order_id: UUID) -> DemoOrder:
    row = await db.get(DemoOrder, (account_id, order_id))
    if row is None:
        raise ApiError(404, "commerce_order_not_found", "找不到此模拟订单。")
    return row


@router.get("/demo/orders/{order_id}")
async def read_order(order_id: UUID, db: DbSession, account: DemoMember) -> dict:
    return order_out(await require_order(db, account.id, order_id))


@router.put("/demo/orders/{order_id}")
async def create_order(order_id: UUID, body: OrderInput, db: DbSession, account: DemoMember) -> dict:
    await lock_account(db, account.id)
    existing = await db.get(DemoOrder, (account.id, order_id))
    if existing is not None:
        if (existing.product_id, existing.variant_id, existing.quantity, existing.address_id) != (
            body.product_id, body.variant_id, body.quantity, body.address_id,
        ):
            raise ApiError(409, "commerce_order_conflict", "这个草稿已生成模拟订单，请查看原订单。")
        return order_out(existing)

    product = PRODUCTS.get(body.product_id)
    variant = next((entry for entry in product["variants"] if entry["id"] == body.variant_id), None) if product else None
    if product is None or variant is None or body.quantity > product["stock"]:
        raise ApiError(409, "commerce_sample_unavailable", "此样品规格或数量当前不可用。")
    address = await db.get(DemoAddress, (account.id, body.address_id))
    if address is None:
        raise ApiError(409, "commerce_address_missing", "请重新选择模拟地址。")
    amount = variant["unitAmount"]
    row = DemoOrder(
        account_id=account.id, id=order_id, product_id=body.product_id, variant_id=body.variant_id,
        quantity=body.quantity, address_id=body.address_id, status="pending", snapshot={
            "catalogVersion": CATALOG_VERSION,
            "product": product["title"],
            "spec": variant["label"],
            "artwork": variant["artwork"],
            "unitAmount": amount,
            "amount": amount * body.quantity,
            "address": address.sample,
            "addressSnapshot": SAMPLE_ADDRESSES[address.sample],
        },
    )
    db.add(row)
    await db.commit()
    return order_out(row)


@router.put("/demo/orders/{order_id}/status")
async def update_status(order_id: UUID, body: StatusInput, db: DbSession, account: DemoMember) -> dict:
    await lock_account(db, account.id)
    row = await require_order(db, account.id, order_id)
    if row.status == body.status:
        return order_out(row)
    if body.status not in TRANSITIONS.get(row.status, ()):
        raise ApiError(409, "commerce_order_status_conflict", "订单状态已更新，请查看当前进度。")
    row.status = body.status
    row.changes = [*row.changes, {"status": body.status, "at": utc_now().isoformat()}]
    await db.commit()
    return order_out(row)
