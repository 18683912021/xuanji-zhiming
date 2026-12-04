from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Path, Query, Request, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.accounts.auth import Identity, Member
from app.accounts.wechat import exchange_session
from app.benefits.quota import has_unlimited_quota
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.payments.models import VirtualPaymentOrder
from app.payments.service import (
    GOODS_EVENT,
    QUERY_INTERVAL,
    REFUND_EVENT,
    accept_push,
    order_view,
    report_offer,
    sync_order,
)
from app.payments.wechat import MAX_PUSH_BYTES, ProviderError, PushCodec, checkout_data

router = APIRouter(prefix="/pay", tags=["微信虚拟支付"])
type PaymentNumber = Annotated[str, Path(pattern=r"^T[0-9a-f]{31}$")]
type Timestamp = Annotated[str, Query(pattern=r"^[0-9]{1,15}$")]
type Nonce = Annotated[str, Query(pattern=r"^[A-Za-z0-9]{1,64}$")]
type Signature = Annotated[str, Query(pattern=r"^[a-f0-9]{40}$")]


class CreateOrder(BaseModel):
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
    price_fen: int = Field(strict=True, gt=0)


@router.post("/order", status_code=201)
async def create_order(payload: CreateOrder, request: Request, db: DbSession, identity: Identity) -> dict:
    session, member = identity
    settings = request.app.state.settings
    if session.transport != "bearer" or member.is_guest:
        raise ApiError(403, "mini_payment_required", "请在微信小程序登录后购买。")
    if has_unlimited_quota(member, settings):
        raise ApiError(409, "admin_unlimited", "此账号的报告精修已不限次。")
    offer = report_offer(settings, request.app.state.agent is not None)
    if offer is None:
        raise ApiError(503, "payment_unavailable", "报告精修购买暂未开放。")
    if payload.price_fen != offer["price_fen"]:
        raise ApiError(409, "payment_price_changed", "商品价格已更新，请刷新后确认。")
    if member.wechat_app_id != settings.wechat_app_id or member.wechat_open_id is None:
        raise ApiError(403, "payment_wechat_required", "请先在账号设置中绑定当前微信。")
    open_id, session_key = await exchange_session(settings, payload.code)
    await db.refresh(member)
    if member.wechat_open_id != open_id or member.wechat_app_id != settings.wechat_app_id:
        raise ApiError(403, "payment_wechat_mismatch", "请使用与当前账号绑定的微信购买。")
    if session_key is None:
        raise ApiError(503, "payment_session_unavailable", "微信支付凭据暂不可用，请稍后重试。")
    now = utc_now()
    order = VirtualPaymentOrder(
        number="T" + uuid4().hex[:31], account_id=member.id, app_id=settings.wechat_app_id,
        open_id=open_id, product_id=settings.wechat_virtual_pay_product_id,
        price_fen=settings.wechat_virtual_pay_price_fen, created_at=now, next_query_at=now + QUERY_INTERVAL,
    )
    signed = checkout_data(settings, order, session_key)
    db.add(order)
    await db.commit()
    return {**order_view(order), "payment": signed}


@router.get("/orders")
async def recent_orders(db: DbSession, account: Member) -> list[dict]:
    orders = await db.scalars(select(VirtualPaymentOrder).where(
        VirtualPaymentOrder.account_id == account.id,
    ).order_by(VirtualPaymentOrder.created_at.desc(), VirtualPaymentOrder.number.desc()).limit(10))
    return [order_view(order) for order in orders]


@router.post("/query/{number}")
async def check_order(number: PaymentNumber, request: Request, db: DbSession, account: Member) -> dict:
    order = await db.get(VirtualPaymentOrder, number)
    if order is None or order.account_id != account.id:
        raise ApiError(404, "payment_order_not_found", "找不到这笔订单。")
    client = request.app.state.wechat_pay
    if client is not None and order.next_query_at is not None:
        # End the read transaction before calling WeChat or obtaining a new row lock.
        await db.commit()
        try:
            await sync_order(request.app.state.sessions, client, number, user_requested=True)
        except ProviderError:
            pass
        except (ValueError, IntegrityError):
            raise ApiError(503, "payment_confirmation_unavailable", "微信订单有待核对，请稍后查看。") from None
        await db.refresh(order)
    return order_view(order)


def push_codec(request: Request) -> PushCodec:
    codec = PushCodec.configured(request.app.state.settings)
    if codec is None:
        raise ApiError(503, "payment_push_unconfigured", "消息推送未配置。")
    return codec


@router.get("/notify", include_in_schema=False)
async def verify_notify_url(
    request: Request, timestamp: Timestamp, nonce: Nonce, signature: Signature,
    echostr: Annotated[str, Query(min_length=1, max_length=255)],
) -> PlainTextResponse:
    if not push_codec(request).verify_url(timestamp, nonce, signature):
        raise ApiError(403, "payment_signature_invalid", "消息验签失败。")
    return PlainTextResponse(echostr)


@router.post("/notify", include_in_schema=False)
async def notify(
    request: Request, db: DbSession, timestamp: Timestamp, nonce: Nonce, msg_signature: Signature,
) -> Response:
    codec = push_codec(request)
    payload = bytearray()
    async for chunk in request.stream():
        payload.extend(chunk)
        if len(payload) > MAX_PUSH_BYTES:
            raise ApiError(413, "payment_notification_too_large", "消息大小超出限制。")
    try:
        message = codec.read(timestamp, nonce, msg_signature, bytes(payload))
    except ValueError:
        raise ApiError(403, "payment_signature_invalid", "消息验签失败。") from None
    event = message.findtext("Event")
    if event not in (GOODS_EVENT, REFUND_EVENT):
        return PlainTextResponse("success")
    try:
        await accept_push(db, message, event, codec.app_id)
    except (ValueError, IntegrityError):
        raise ApiError(503, "payment_notification_unmatched", "支付消息有待核对。") from None
    ack = codec.reply(b"<xml><ErrCode>0</ErrCode><ErrMsg>success</ErrMsg></xml>")
    return Response(ack, media_type="application/xml")
