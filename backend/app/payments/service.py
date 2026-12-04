import asyncio
import logging
from datetime import timedelta
from xml.etree.ElementTree import Element

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.db import utc_now
from app.payments.models import VirtualPaymentOrder
from app.payments.wechat import ProviderError, PushCodec, WeChatPay

logger = logging.getLogger(__name__)
QUERY_INTERVAL = timedelta(minutes=5)
QUERY_COOLDOWN = timedelta(seconds=8)
GOODS_EVENT = "xpay_goods_deliver_notify"
REFUND_EVENT = "xpay_refund_notify"


def report_offer(settings: Settings, ai_available: bool) -> dict | None:
    if not (
        ai_available and settings.wechat_virtual_pay_enabled
        and settings.wechat_payment_configured and PushCodec.configured(settings)
    ):
        return None
    return {
        "title": "额外 1 次报告精修",
        "price_fen": settings.wechat_virtual_pay_price_fen,
        "ios_enabled": settings.wechat_virtual_pay_ios_enabled,
    }


def order_view(order: VirtualPaymentOrder) -> dict:
    return {
        "number": order.number,
        "state": order.state,
        "price_fen": order.price_fen,
        "created_at": order.created_at,
    }


def payment_id(value: object) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= 128 or not value.isascii():
        raise ValueError("invalid provider order number")
    return value


def amount(value: object, ceiling: int) -> int:
    if type(value) is not int or not 0 <= value <= ceiling:
        raise ValueError("invalid paid amount")
    return value


def deliver(order: VirtualPaymentOrder, provider_id: str, paid_fen: int) -> None:
    if order.state == "pending":
        order.provider_order_id = provider_id
        order.paid_fen = paid_fen
        order.state = "delivered"


def refund(order: VirtualPaymentOrder, provider_id: str) -> None:
    if order.provider_order_id is None:
        order.provider_order_id = provider_id
    order.state = "refunded"
    order.next_query_at = None


def field(root: Element, name: str) -> str:
    nodes = root.findall(name)
    if len(nodes) != 1 or not nodes[0].text:
        raise ValueError("missing notification field")
    return nodes[0].text


async def accept_push(db: AsyncSession, root: Element, event: str, app_id: str) -> None:
    number = field(root, "OutTradeNo" if event == GOODS_EVENT else "MchOrderId")
    order = await db.get(VirtualPaymentOrder, number, with_for_update=True)
    if (
        order is None or order.app_id != app_id
        or order.open_id != field(root, "OpenId")
    ):
        raise ValueError("unmatched payment order")
    if event == GOODS_EVENT:
        if (
            field(root, "Env") != "0"
            or field(root, "GoodsInfo/ProductId") != order.product_id
            or field(root, "GoodsInfo/Quantity") != "1"
            or field(root, "GoodsInfo/Attach") != order.number
            or int(field(root, "GoodsInfo/OrigPrice")) != order.price_fen
        ):
            raise ValueError("goods do not match order")
        paid_fen = amount(int(field(root, "GoodsInfo/ActualPrice")), order.price_fen)
        if order.state != "pending":
            return
        # Apple orders may lack WeChatPayInfo. A signed query supplies the platform order ID.
        provider_id = payment_id(field(root, "WeChatPayInfo/MchOrderNo"))
        deliver(order, provider_id, paid_fen)
        order.next_query_at = None
    elif field(root, "RetCode") == "0":
        provider_id = payment_id(field(root, "WxOrderId"))
        refund_fen = amount(int(field(root, "RefundFee")), order.price_fen)
        if order.state == "refunded":
            return
        if refund_fen == (order.paid_fen if order.paid_fen is not None else order.price_fen):
            refund(order, provider_id)
        else:
            order.next_query_at = utc_now()
    await db.commit()


async def sync_order(
    sessions: async_sessionmaker[AsyncSession], client: WeChatPay, number: str, *, user_requested: bool = False,
) -> None:
    now = utc_now()
    async with sessions.begin() as db:
        local = await db.get(VirtualPaymentOrder, number, with_for_update=True)
        if (
            local is None or local.app_id != client.settings.wechat_app_id
            or local.state in {"refunded", "closed"} or local.next_query_at is None
            or (not user_requested and local.next_query_at > now)
            or (local.last_query_at and local.last_query_at + QUERY_COOLDOWN > now)
        ):
            return
        local.last_query_at = now
        retry_interval = timedelta(hours=1) if now - local.created_at >= timedelta(days=1) else QUERY_INTERVAL
        local.next_query_at = now + retry_interval
        open_id = local.open_id

    remote = await client.query_order(number, open_id)
    async with sessions.begin() as db:
        order = await db.get(VirtualPaymentOrder, number, with_for_update=True)
        if order is None or order.state in {"refunded", "closed"}:
            return
        if (
            remote.get("order_id") != number or remote.get("env_type", 1) != 1
            or remote.get("order_type") not in (0, 7) or remote.get("order_fee") != order.price_fen
        ):
            raise ValueError("queried payment order did not match")
        state = remote.get("status")
        if state in (0, 1):
            return
        if state == 6 and order.state == "pending":
            order.state, order.next_query_at = "closed", None
            return
        provider_id = payment_id(remote.get("wx_order_id"))
        if order.provider_order_id is not None and order.provider_order_id not in (
            provider_id, remote.get("channel_order_id")
        ):
            raise ValueError("queried provider order number did not match")
        if state == 8 and remote.get("left_fee") == 0:
            refund(order, provider_id)
            return
        if state not in (2, 3, 4):
            return
        deliver(order, provider_id, amount(remote.get("paid_fee"), order.price_fen))
        if state == 4:
            order.next_query_at = None
            return

    # Local delivery is committed first, so a failed acknowledgment can safely retry.
    await client.acknowledge_delivery(number)
    async with sessions.begin() as db:
        order = await db.get(VirtualPaymentOrder, number, with_for_update=True)
        if order is not None and order.state == "delivered":
            order.next_query_at = None


async def sync_pending_orders(sessions: async_sessionmaker[AsyncSession], client: WeChatPay) -> None:
    while True:
        try:
            async with sessions() as db:
                due = list(await db.scalars(select(VirtualPaymentOrder.number).where(
                    VirtualPaymentOrder.app_id == client.settings.wechat_app_id,
                    VirtualPaymentOrder.next_query_at <= utc_now(),
                ).order_by(VirtualPaymentOrder.next_query_at).limit(20)))
            for number in due:
                try:
                    await sync_order(sessions, client, number)
                except (ProviderError, ValueError, SQLAlchemyError) as error:
                    logger.warning("WeChat virtual order reconciliation pending (%s)", type(error).__name__)
        except SQLAlchemyError:
            logger.warning("WeChat virtual payment reconciliation could not read pending orders")
        await asyncio.sleep(60)
