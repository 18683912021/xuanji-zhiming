import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from itertools import combinations
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4
from xml.etree import ElementTree

import httpx2
import pytest
from fastapi.testclient import TestClient
from openai import AsyncOpenAI
from pydantic import SecretStr
from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel
from sqlalchemy import insert, select, update

from app.accounts.models import Account, EmailChallenge
from app.agent import knowledge
from app.agent.evidence import reading_snapshot
from app.agent.models import EMBEDDING_DIMENSIONS, Conversation, KnowledgeChunk, PrivateRole, Turn
from app.agent.workflow import build_agent
from app.benefits.models import QuotaEntry
from app.benefits.quota import (
    FREE_LIMITS,
    has_unlimited_quota,
    lock_account,
    reserve,
    settle,
    window,
)
from app.core.config import Settings
from app.core.db import utc_now
from app.main import create_app
from app.payments.wechat import PushCodec, push_digest, sign_payload
from app.readings import rules
from app.readings.models import Reading, ReadingShare

API = "/api/v1"
ORIGIN = "http://127.0.0.1:5173"
PASSWORD = "a-development-only-password"
WECHAT_FIXTURE_APP_ID = "wechat-integration-test"
BIRTH = {"year": 2022, "month": 8, "day": 28, "birth_time": "01:50"}


@pytest.fixture
def client(monkeypatch):
    url = os.environ.get("TEST_DATABASE_URL")
    if url is None:
        pytest.skip("TEST_DATABASE_URL is required for MySQL integration tests")
    app = create_app(
        Settings(
            database_url=url,
            ai_api_key=None,
            ai_model="",
            development_admin_password=None,
            smtp_host="smtp.example.com",
            smtp_sender="auth@example.com",
            auth_code_secret=SecretStr("x" * 40),
            wechat_app_id=WECHAT_FIXTURE_APP_ID,
            wechat_app_secret=SecretStr("wechat-test-only"),
        )
    )
    app.state.test_mail = {}

    async def capture_email(settings, email, purpose, code):
        app.state.test_mail[email, purpose] = code

    monkeypatch.setattr("app.accounts.verification.deliver_code", capture_email)
    with TestClient(app) as test_client:
        assert test_client.get("/api/health/ready").status_code == 200
        yield test_client


def request_code(client, email, purpose, headers=None):
    endpoint = {
        "bind_email": "email/code",
        "reset_password": "send-code",
        "email_login": "email/login/code",
    }[purpose]
    response = client.post(f"{API}/auth/{endpoint}", headers=headers, json={"email": email})
    assert response.status_code == 200, response.text
    assert response.json() == {"cooldown": 30, "expires_in": 300}
    return client.app.state.test_mail[email.casefold(), purpose]


@pytest.fixture
def question_model(client, monkeypatch):
    state = client.app.state
    monkeypatch.setattr(state, "settings", state.settings.model_copy(update={
        "ai_model": "test-question", "ai_api_key": SecretStr("test-question-key"),
    }))
    completion = AsyncMock(return_value=SimpleNamespace(choices=[SimpleNamespace(
        finish_reason="stop", message=SimpleNamespace(content='{"meaningful":true}'),
    )]))
    monkeypatch.setattr(state, "ai_client", SimpleNamespace(chat=SimpleNamespace(
        completions=SimpleNamespace(create=completion),
    )))
    return completion


def session_headers(response):
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def execute_in_test_db(client, statement):
    async def execute():
        async with client.app.state.sessions.begin() as db:
            await db.execute(statement)

    client.portal.call(execute)


def existing_account_ids(client):
    async def fetch():
        async with client.app.state.sessions() as db:
            return tuple(await db.scalars(select(Account.id)))

    return client.portal.call(fetch)


def test_knowledge_retrieval_keeps_alias_and_vector_matches(client, monkeypatch):
    vector = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
    role = uuid4().hex[:12]
    model = "test-embedding"
    common = {"title": "测试片段", "text": "片段内容", "source": "测试资料", "version": "1"}
    chunks = [
        ("alias", role, ["术语"], None, None),
        ("nearest", role, [], vector, model),
        ("different-model", role, [], vector, "other-model"),
        ("different-role", "other-role", [], vector, model),
        ("opposite", role, [], [-value for value in vector], model),
    ]
    execute_in_test_db(
        client,
        KnowledgeChunk.__table__.insert().values(
            [
                {
                    **common,
                    "id": role + "-" + key,
                    "role": scope,
                    "tags": tags,
                    "embedding": embedding,
                    "embedding_model": embedding_model,
                }
                for key, scope, tags, embedding, embedding_model in chunks
            ]
        ),
    )

    async def fake_embed(*args):
        return [vector]

    monkeypatch.setattr(knowledge, "embed", fake_embed)
    state = client.app.state
    settings = state.settings.model_copy(update={"ai_embedding_model": model})
    retrieved = client.portal.call(
        knowledge.retrieve, state.sessions, settings, object(), role, "术语怎么用？"
    )
    assert list(retrieved) == [role + "-alias", role + "-nearest"]


def register_user(client, username=None):
    result = client.post(
        f"{API}/auth/register",
        json={
            "username": username or f"user_{uuid4().hex[:12]}",
            "password": PASSWORD,
            "transport": "bearer",
        },
    )
    assert result.status_code == 201, result.text
    return result


def test_commerce_access_is_public_but_simulation_is_bound_to_the_allowlist(client):
    settings = client.app.state.settings.model_copy(
        update={"environment": "development", "commerce_catalog_enabled": None}
    )
    client.app.state.settings = settings
    route = f"{API}/commerce/availability"
    account = register_user(client)
    other = register_user(client)
    guest = client.post(f"{API}/auth/guest", json={"transport": "bearer"})
    assert guest.status_code == 201
    account_id = account.json()["account"]["id"]
    guest_id = guest.json()["account"]["id"]
    public_access = {"catalog": True, "benefits": True, "demo_account_id": None}

    response = client.get(route)
    assert response.headers["cache-control"] == "private, no-store"
    assert response.json() == public_access
    assert client.get(route, headers=session_headers(account)).json() == public_access

    client.app.state.settings = settings.model_copy(
        update={
            "commerce_catalog_enabled": False,
            "commerce_benefits_enabled": False,
            "commerce_demo_enabled": True,
            "commerce_demo_account_ids": (UUID(account_id), UUID(guest_id)),
        }
    )
    closed = {"catalog": False, "benefits": False, "demo_account_id": None}
    for session in (other, guest):
        assert client.get(route, headers=session_headers(session)).json() == closed
    assert client.get(route, headers=session_headers(account)).json() == {
        **closed,
        "demo_account_id": account_id,
    }

    client.app.state.settings = client.app.state.settings.model_copy(update={"environment": "production"})
    assert client.get(route, headers=session_headers(account)).json() == closed
    assert client.post(f"{API}/commerce/payment", headers=session_headers(account), json={}).status_code == 404



def test_commerce_demo_checkout_is_atomic_and_preserves_its_snapshot(client):
    owner, other, ordinary = (register_user(client) for _ in range(3))
    ids = tuple(UUID(response.json()["account"]["id"]) for response in (owner, other))
    client.app.state.settings = client.app.state.settings.model_copy(update={
        "environment": "development", "commerce_demo_enabled": True,
        "commerce_demo_account_ids": ids,
    })
    path = f"{API}/commerce"
    headers = session_headers(owner)
    owner_orders = f"{path}/demo/orders"
    order_id = uuid4()
    order_path = f"{owner_orders}/{order_id}"
    north, south = uuid4(), uuid4()
    address_path = f"{path}/demo/addresses"
    for identity in ({}, session_headers(ordinary)):
        assert client.get(address_path, headers=identity).status_code == 403
        assert client.get(f"{path}/catalog?mode=demo", headers=identity).status_code == 403
    catalog = client.get(f"{path}/catalog").json()
    assert len(catalog["categories"]) == 5
    assert catalog["products"][0]["variants"][1]["id"] == "journal-smoke"
    assert client.get(address_path, headers=headers).json()["items"] == []

    first = client.put(f"{address_path}/{north}", headers=headers, json={"sample": "north"})
    assert first.json()["items"] == [{"id": str(north), "sample": "north", "isDefault": True}]
    assert client.put(f"{address_path}/{south}", headers=headers, json={"sample": "south"}).status_code == 200
    assert client.put(f"{address_path}/{uuid4()}", headers=headers, json={"sample": "south"}).status_code == 409
    assert client.put(f"{address_path}/{south}", headers=headers, json={"sample": "我的真实地址"}).status_code == 422
    other_address = uuid4()
    assert client.put(f"{address_path}/{other_address}", headers=session_headers(other), json={"sample": "west"}).status_code == 200

    payload = {"product_id": "journal", "variant_id": "journal-smoke", "quantity": 3, "address_id": str(south)}
    result = client.put(order_path, headers=headers, json={**payload, "address_id": str(other_address)})
    assert result.status_code == 409 and result.json()["error"]["code"] == "commerce_address_missing"
    assert client.put(order_path, headers=headers, json={**payload, "quantity": 99}).status_code == 409
    assert client.put(order_path, headers=headers, json={**payload, "amount": 1}).status_code == 422

    with ThreadPoolExecutor(max_workers=3) as pool:
        writes = list(pool.map(lambda _: client.put(order_path, headers=headers, json=payload), range(3)))
    assert all(item.status_code == 200 for item in writes)
    order = writes[0].json()
    assert all(item.json() == order for item in writes)
    assert order["id"] == str(order_id)
    assert (order["spec"], order["amount"], order["status"], order["address"]) == ("烟雾紫 · 64 页", 108, "pending", "south")
    assert client.get(owner_orders, headers=headers).json() == [order]
    assert client.put(order_path, headers=headers, json={**payload, "quantity": 2}).json()["error"]["code"] == "commerce_order_conflict"
    assert client.get(order_path, headers=session_headers(other)).status_code == 404

    kept = client.delete(f"{address_path}/{north}", headers=headers).json()["items"]
    assert kept == [{"id": str(south), "sample": "south", "isDefault": True}]
    changed = client.put(f"{address_path}/{south}", headers=headers, json={"sample": "west"})
    assert changed.json()["items"] == [{"id": str(south), "sample": "west", "isDefault": True}]
    assert client.get(order_path, headers=headers).json() == order
    assert client.delete(f"{address_path}/{south}", headers=headers).json()["items"] == []
    assert client.put(order_path, headers=headers, json=payload).json() == order

    def status(value):
        return client.put(order_path + "/status", headers=headers, json={"status": value})

    assert status("after_sales").status_code == 409
    cancelled = status("cancelled").json()
    assert cancelled["status"] == "cancelled" and cancelled["addressSnapshot"] == order["addressSnapshot"]
    assert len(cancelled["changes"]) == 1 and status("cancelled").json() == cancelled
    assert client.get(owner_orders + "?filter=active", headers=headers).json() == []
    assert client.get(owner_orders + "?filter=ended", headers=headers).json() == [cancelled]
    assert client.get(owner_orders + "?filter=activity", headers=headers).json() == []

    opened = client.app.state.settings
    for settings in (
        {"commerce_demo_enabled": False},
        {"environment": "production", "commerce_catalog_enabled": True},
    ):
        client.app.state.settings = opened.model_copy(update=settings)
        assert client.get(f"{path}/catalog", headers=headers).status_code == 200
        assert client.get(f"{path}/catalog?mode=demo", headers=headers).status_code == 403
        assert client.get(order_path, headers=headers).status_code == 403
        assert client.put(order_path, headers=headers, json=payload).status_code == 403
    client.app.state.settings = opened.model_copy(update={"commerce_catalog_enabled": False})
    assert client.get(f"{path}/catalog").status_code == 404
    assert client.get(f"{path}/catalog?mode=demo", headers=headers).status_code == 200

def test_eight_character_passwords_and_reserved_admin_name(client):
    route = f"{API}/auth"
    payload = {
        "username": f"eight_{uuid4().hex[:12]}",
        "password": "pass2026",
        "transport": "bearer",
    }
    assert (
        client.post(f"{route}/register", json={**payload, "password": "pass202"}).status_code == 422
    )
    reserved = client.post(f"{route}/register", json={**payload, "username": "ADMIN"})
    assert reserved.status_code == 409
    member = client.post(f"{route}/register", json=payload)
    assert member.status_code == 201
    assert member.json()["account"]["is_admin"] is False
    headers = session_headers(member)
    update = {"current_password": payload["password"], "password": "next2026"}
    assert (
        client.put(
            f"{route}/credentials", headers=headers, json={**update, "password": "next202"}
        ).status_code
        == 422
    )
    assert client.put(f"{route}/credentials", headers=headers, json=update).status_code == 200
    assert (
        client.post(
            f"{route}/login",
            json={"identifier": payload["username"], "password": update["password"]},
        ).status_code
        == 200
    )


def test_development_admin_is_seeded_once_and_disabled_in_production(client, monkeypatch):
    route = f"{API}/auth"
    config = client.app.state.settings
    password = "devtest8"
    login = {"identifier": "admin", "password": password, "transport": "bearer"}
    first = config.model_copy(
        update={"environment": "development", "development_admin_password": SecretStr(password)}
    )
    with TestClient(create_app(first)) as local:
        entered = local.post(f"{route}/login", json=login)
        assert entered.status_code == 200, entered.text
        account = entered.json()["account"]
        assert account["is_admin"] is True and account["is_guest"] is False
        headers = session_headers(entered)
        assert local.get(f"{route}/session", headers=headers).json() == account
        benefits = f"{API}/me/benefits"
        overview = local.get(benefits, headers=headers).json()
        assert overview["unlimited"] and not overview["trial"]["available"]
        assert local.post(benefits + "/trial", headers=headers).json()["trial"]["started_at"] is None
        async def reply(state, context):
            from app.agent.schemas import Reply
            return Reply(text="先看本次结果。"), {}

        monkeypatch.setattr("app.agent.router.run_model", reply)
        local.app.state.agent = object()
        card = create_reading(local, "tarot", {"positions": [7]}, headers).json()
        chat = local.post(f"{API}/ai/conversations", headers=headers,
                          json={"role": "tarot", "reading_id": card["id"]}).json()["id"]
        for index in range(6):
            turn = local.post(f"{API}/ai/conversations/{chat}/turns", headers=headers, json={
                "client_message_id": str(uuid4()), "text": f"请解读第 {index + 1} 个方向", "task": "reading",
            })
            assert event_payloads(turn)[-1]["status"] == "complete"
        profiles = f"{API}/me/profiles"
        saved = local.get(profiles, headers=headers).json()
        assert [(item["name"], item["is_default"]) for item in saved] == [
            ("林晚", True),
            ("顾宁", False),
        ]
        left, right = saved
        assert create_reading(local, "bazi", {"profile_id": left["id"]}, headers).status_code == 200
        pair = {"first_id": left["id"], "second_id": right["id"]}
        assert create_reading(local, "match-bazi", pair, headers).status_code == 200
        member = session_headers(register_user(local))
        assert local.get(profiles, headers=member).json() == []
        assert local.get(f"{profiles}/{right['id']}", headers=member).status_code == 404
        assert local.put(f"{profiles}/{right['id']}/default", headers=headers).status_code == 200
        revised = {"name": "编辑后的顾宁", "birth": right["birth"], "details": right["details"]}
        assert (
            local.put(f"{profiles}/{right['id']}", headers=headers, json=revised).status_code == 200
        )
        assert local.delete(f"{profiles}/{left['id']}", headers=headers).status_code == 204

    restarted = first.model_copy(
        update={"development_admin_password": SecretStr("different-password")}
    )
    with TestClient(create_app(restarted)) as local:
        assert local.post(f"{route}/login", json=login).json()["account"]["id"] == account["id"]
        saved = local.get(profiles, headers=headers).json()
        assert [(item["id"], item["name"], item["is_default"]) for item in saved] == [
            (right["id"], revised["name"], True),
        ]

    production = first.model_copy(update={"environment": "production", "cookie_secure": True})
    with TestClient(create_app(production)) as deployed:
        assert deployed.post(f"{route}/login", json=login).status_code == 403
        assert deployed.get(f"{route}/session", headers=session_headers(entered)).status_code == 401


def test_production_admin_signs_in_and_receives_operational_permissions(client):
    admin = register_user(client).json()["account"]
    member = register_user(client).json()["account"]
    origin = "https://production.example.test"
    settings = client.app.state.settings.model_copy(update={
        "environment": "production",
        "cookie_secure": True,
        "web_origins": (origin,),
        "production_admin_account_id": UUID(admin["id"]),
    })
    route = f"{API}/auth"
    content = f"{API}/content/home-events/summary"
    community = f"{API}/community/me/permissions"
    with TestClient(create_app(settings), base_url=origin) as deployed:
        for transport in ("web", "bearer"):
            entered = deployed.post(
                f"{route}/login",
                headers={"Origin": origin},
                json={"identifier": admin["username"], "password": PASSWORD, "transport": transport},
            )
            assert entered.status_code == 200, entered.text
            assert entered.json()["account"]["is_admin"] is True
            headers = session_headers(entered) if transport == "bearer" else {"Origin": origin}
            assert deployed.get(f"{route}/session", headers=headers).json()["is_admin"] is True
            assert deployed.get(content, headers=headers).status_code == 200
            assert deployed.get(community, headers=headers).json() == {"can_review": True}
            assert deployed.delete(f"{route}/session", headers=headers).status_code == 204

        ordinary = deployed.post(
            f"{route}/login",
            json={"identifier": member["username"], "password": PASSWORD, "transport": "bearer"},
        )
        assert ordinary.status_code == 200
        assert ordinary.json()["account"]["is_admin"] is False
        headers = session_headers(ordinary)
        assert deployed.get(content, headers=headers).status_code == 403
        assert deployed.get(community, headers=headers).json() == {"can_review": False}


def test_virtual_payment_signatures_match_reference_values():
    assert push_digest("AAAAA", "1714036504", "1514711492") == "f464b24fc39322e44b38aa78f5edd27bd1441696"
    assert sign_payload("Jefe", "what do ya want for nothing?") == (
        "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"
    )


def test_virtual_payment_delivers_once_and_revokes_a_refunded_credit(client, monkeypatch):
    open_id = "test-payment-" + uuid4().hex
    price = 321
    settings = client.app.state.settings.model_copy(update={
        "wechat_virtual_pay_enabled": True, "wechat_virtual_pay_offer_id": "fixture-offer",
        "wechat_virtual_pay_app_key": SecretStr("fixture-payment-key"),
        "wechat_virtual_pay_product_id": "fixture-polish",
        "wechat_virtual_pay_price_fen": price,
        "wechat_push_token": SecretStr("fixture-push-token"),
        "wechat_push_encoding_aes_key": SecretStr("A" * 43),
    })
    exchange = AsyncMock(return_value=(open_id, "fixture-session-key"))
    monkeypatch.setattr("app.accounts.wechat.exchange_session", exchange)
    monkeypatch.setattr("app.payments.router.exchange_session", exchange)
    query = AsyncMock()
    ack = AsyncMock()
    monkeypatch.setattr("app.payments.wechat.WeChatPay.query_order", query)
    monkeypatch.setattr("app.payments.wechat.WeChatPay.acknowledge_delivery", ack)
    codec = PushCodec.configured(settings)
    assert codec is not None

    with TestClient(create_app(settings)) as deployed:
        deployed.app.state.agent = object()
        entered = deployed.post(f"{API}/auth/wechat", json={"code": "fixture-login"})
        assert entered.status_code == 200, entered.text
        owner = UUID(entered.json()["account"]["id"])
        headers = session_headers(entered)
        other = session_headers(register_user(deployed))

        def create():
            value = deployed.post(f"{API}/pay/order", headers=headers, json={"code": "fixture-pay", "price_fen": price})
            assert value.status_code == 201, value.text
            return value.json()

        def credits():
            return deployed.get(f"{API}/me/benefits", headers=headers).json()["polish_credits"]

        def push(xml, *, tampered=False):
            body = codec.reply(xml.encode())
            meta = ElementTree.fromstring(body)
            response = deployed.post(f"{API}/pay/notify", content=body, params={
                "timestamp": meta.findtext("TimeStamp"), "nonce": meta.findtext("Nonce"),
                "msg_signature": "0" * 40 if tampered else meta.findtext("MsgSignature"),
            })
            if not tampered and response.status_code == 200:
                out = ElementTree.fromstring(response.text)
                clear = codec.read(out.findtext("TimeStamp"), out.findtext("Nonce"),
                                   out.findtext("MsgSignature"), response.content)
                assert clear.findtext("ErrCode") == "0"
            return response

        result = create()
        number = result["number"]
        signed = result["payment"]
        assert signed["mode"] == "short_series_goods"
        assert json.loads(signed["signData"]) == {
            "offerId": "fixture-offer", "buyQuantity": 1, "env": 0, "currencyType": "CNY",
            "productId": "fixture-polish", "goodsPrice": price, "outTradeNo": number, "attach": number,
        }
        assert signed["paySig"] == sign_payload("fixture-payment-key", signed["signData"], "requestVirtualPayment")
        assert signed["signature"] == sign_payload("fixture-session-key", signed["signData"])
        assert deployed.post(f"{API}/pay/query/{number}", headers=other).status_code == 404
        assert credits() == 0
        platform_order = "provider-" + uuid4().hex
        message = (
            f"<xml><Event>xpay_goods_deliver_notify</Event><OpenId>{open_id}</OpenId>"
            f"<OutTradeNo>{number}</OutTradeNo><Env>0</Env><WeChatPayInfo>"
            f"<MchOrderNo>{platform_order}</MchOrderNo></WeChatPayInfo><GoodsInfo>"
            f"<ProductId>fixture-polish</ProductId><Quantity>1</Quantity><Attach>{number}</Attach>"
            f"<OrigPrice>{price}</OrigPrice><ActualPrice>{price}</ActualPrice></GoodsInfo></xml>"
        )
        assert push(message, tampered=True).status_code == 403
        assert push(message.replace("<Quantity>1", "<Quantity>2")).status_code == 503
        assert credits() == 0
        assert push(message).status_code == push(message).status_code == 200
        assert credits() == 1

        async def use_credit():
            now = utc_now()
            day = window(now)[0]
            async with deployed.app.state.sessions.begin() as db:
                await lock_account(db, owner)
                for count in range(FREE_LIMITS["ai"]):
                    db.add(QuotaEntry(
                        account_id=owner, kind="ai", operation=f"fixture-free:{count}",
                        day=day, reason="assistant_answer", state="consumed", attempt_id=uuid4(),
                        lease_until=now, accepted_at=now, updated_at=now,
                    ))
            for delivered in (False, True):
                async with deployed.app.state.sessions.begin() as db:
                    await lock_account(db, owner)
                    attempt = uuid4()
                    slot = await reserve(db, owner, "ai", "test-polish", "report_polish", attempt,
                                         now + timedelta(minutes=1), now=now)
                    assert slot.reason == "report_polish_paid"
                    assert await settle(db, owner, "ai", "test-polish", attempt, delivered=delivered) is delivered

        deployed.portal.call(use_credit)
        assert credits() == 0

        retry = create()["number"]
        assert retry != number
        second_platform_order = "provider-" + uuid4().hex
        query.return_value = {
            "order_id": retry, "order_type": 7, "order_fee": price, "paid_fee": price,
            "status": 2, "env_type": 1, "wx_order_id": second_platform_order,
        }
        assert deployed.post(f"{API}/pay/query/{retry}", headers=headers).json()["state"] == "delivered"
        ack.assert_awaited_once_with(retry)
        assert credits() == 1
        refund = (
            f"<xml><Event>xpay_refund_notify</Event><OpenId>{open_id}</OpenId>"
            f"<MchOrderId>{retry}</MchOrderId><WxOrderId>{second_platform_order}</WxOrderId>"
            f"<RetCode>0</RetCode><RefundFee>{price}</RefundFee></xml>"
        )
        assert push(refund).status_code == 200
        assert credits() == 0
        assert deployed.post(f"{API}/pay/query/{retry}", headers=headers).json()["state"] == "refunded"


def bind_member_email(client, headers, email):
    code = request_code(client, email, "bind_email", headers)
    response = client.post(
        f"{API}/auth/email/bind",
        headers=headers,
        json={
            "email": email,
            "code": code,
            "current_password": PASSWORD,
        },
    )
    assert response.status_code == 200, response.text
    return response


def headers_for(client, *, email=None):
    if email is None:
        response = client.post(f"{API}/auth/guest", json={"transport": "bearer"})
    else:
        response = register_user(client)
        bind_member_email(client, session_headers(response), email)
    assert response.status_code == 201, response.text
    return session_headers(response)


def create_reading(client, kind, payload, headers, key=None):
    return client.post(
        f"{API}/readings/{kind}",
        json=payload,
        headers={**headers, "Idempotency-Key": key or uuid4().hex},
    )


def event_payloads(response):
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    return [
        json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")
    ]


def test_guest_cookie_upgrade_keeps_readings_and_requires_same_origin(client):
    guest = client.post(f"{API}/auth/guest", json={})
    assert guest.status_code == 201
    assert "HttpOnly" in guest.headers["set-cookie"]
    assert create_reading(client, "tarot", {}, {}).status_code == 403
    request = create_reading(client, "tarot", {}, {"Origin": ORIGIN})
    assert request.status_code == 200
    identifier = request.json()["id"]
    username = f"user_{uuid4().hex[:12]}"
    result = client.post(
        f"{API}/auth/register",
        headers={"Origin": ORIGIN},
        json={
            "username": username,
            "password": PASSWORD,
            "display_name": "测试",
        },
    )
    assert result.status_code == 201, result.text
    assert result.json()["account"]["id"] == guest.json()["account"]["id"]
    assert (
        client.patch(
            f"{API}/readings/{identifier}", headers={"Origin": ORIGIN}, json={"saved": True}
        ).json()["saved"]
        is True
    )
    assert (
        client.get(f"{API}/readings/{identifier}", headers=headers_for(client)).status_code == 404
    )
    assert client.delete(f"{API}/auth/session", headers={"Origin": ORIGIN}).status_code == 204
    assert client.get(f"{API}/auth/session").status_code == 401
    assert (
        client.post(
            f"{API}/auth/login",
            json={"identifier": username, "password": PASSWORD, "transport": "bearer"},
        ).status_code
        == 200
    )


@pytest.mark.parametrize("method", ["register", "wechat"])
def test_new_account_can_leave_guest_records_behind(client, monkeypatch, method):
    async def exchange_stub(settings, code):
        assert code == "confirmed-test-code"
        return "isolated-openid-" + uuid4().hex

    monkeypatch.setattr("app.accounts.wechat.exchange_code", exchange_stub)
    guest = client.post(f"{API}/auth/guest", json={"transport": "bearer"})
    previous = session_headers(guest)
    reading = create_reading(client, "tarot", {}, previous).json()["id"]
    fields = (
        {"username": f"user_{uuid4().hex[:12]}", "password": PASSWORD, "transport": "bearer"}
        if method == "register"
        else {"code": "confirmed-test-code"}
    )
    member = client.post(
        f"{API}/auth/{method}", headers=previous, json={**fields, "preserve_guest": False}
    )
    assert member.status_code in (200, 201), member.text
    assert member.json()["account"]["id"] != guest.json()["account"]["id"]
    assert client.get(f"{API}/readings/{reading}", headers=session_headers(member)).status_code == 404
    assert client.get(f"{API}/readings/{reading}", headers=previous).status_code == 200


def test_registration_username_and_email_login_share_account_and_limits(client):
    route = f"{API}/auth"
    username = f"User_{uuid4().hex[:12]}"
    email = f"{uuid4().hex}@example.com"
    registered = register_user(client, username)
    member = registered.json()["account"]
    headers = session_headers(registered)
    assert member["username"] == username.lower() and member["email"] is None
    assert not member["is_guest"] and member["password_set"]
    assert not client.app.state.test_mail
    duplicate = client.post(
        f"{route}/register", json={"username": username.upper(), "password": PASSWORD}
    )
    assert duplicate.status_code == 409 and duplicate.json()["error"]["code"] == "username_in_use"
    assert (
        client.post(
            f"{route}/register", json={"username": "a@b.com", "password": PASSWORD}
        ).status_code
        == 422
    )
    duplicate_owner = session_headers(register_user(client))
    logged_in = client.post(
        f"{route}/login", json={"identifier": username.upper(), "password": PASSWORD}
    )
    assert logged_in.status_code == 200 and logged_in.json()["account"]["id"] == member["id"]
    before_bind = client.post(f"{route}/login", json={"identifier": email, "password": PASSWORD})
    assert before_bind.status_code == 401
    old_cookie = logged_in.headers["set-cookie"].split(";", 1)[0]
    bound = bind_member_email(client, headers, email)
    assert bound.json()["id"] == member["id"]
    assert bound.json()["username"] == username.lower()
    assert (
        client.post(
            f"{route}/email/code", headers=duplicate_owner, json={"email": email}
        ).status_code
        == 409
    )

    def sign_in(identifier, password):
        return client.post(
            f"{route}/login",
            json={"identifier": identifier, "password": password, "transport": "bearer"},
        )

    assert sign_in(email, PASSWORD).json()["account"]["id"] == member["id"]
    for identifier in (username, email, username.upper(), email.upper(), username) * 3:
        assert sign_in(identifier, "incorrect-password").status_code == 401
    blocked = sign_in(email, PASSWORD)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "password_attempts_exceeded"
    assert (
        client.post(f"{route}/login-code", json={"email": email, "code": "001200"}).status_code
        == 404
    )

    code = request_code(client, email, "reset_password")
    updated = {"email": email, "code": code, "password": "newkey89"}
    assert client.post(f"{route}/reset-password", json=updated).status_code == 204
    assert client.get(f"{route}/session").status_code == 401
    assert client.get(f"{route}/session", headers={"Cookie": old_cookie}).status_code == 401
    assert client.get(f"{route}/session", headers=headers).status_code == 401
    assert client.post(f"{route}/reset-password", json=updated).status_code == 401
    assert sign_in(email, PASSWORD).status_code == 401
    assert sign_in(username, updated["password"]).status_code == 200
    assert sign_in(email, updated["password"]).status_code == 200


def test_binding_code_scope_attempt_limit_and_expiration(client):
    route = f"{API}/auth"
    owner = session_headers(register_user(client))
    other = session_headers(register_user(client))
    email = f"{uuid4().hex}@example.com"
    code = request_code(client, email, "bind_email", owner)
    payload = {"email": email, "code": code, "current_password": PASSWORD}
    assert (
        client.post(f"{route}/email/code", json={"email": email}, headers=owner).status_code == 429
    )
    assert client.post(f"{route}/email/bind", json=payload, headers=other).status_code == 401
    assert (
        client.post(f"{route}/reset-password", json={**payload, "password": PASSWORD}).status_code
        == 401
    )
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(4):
        assert (
            client.post(
                f"{route}/email/bind", json={**payload, "code": wrong}, headers=owner
            ).status_code
            == 401
        )
    assert client.post(f"{route}/email/bind", json=payload, headers=owner).status_code == 429
    execute_in_test_db(
        client,
        update(EmailChallenge)
        .where(EmailChallenge.email == email)
        .values(expires_at=utc_now() - timedelta(seconds=1)),
    )
    expired = client.post(f"{route}/email/bind", json=payload, headers=owner)
    assert expired.status_code == 401 and expired.json()["error"]["code"] == "code_expired"


def test_existing_email_account_can_add_username_without_replacing_password(client):
    from argon2 import PasswordHasher

    from app.accounts.models import Account

    user_id = uuid4()
    email = f"{uuid4().hex}@example.com"
    execute_in_test_db(
        client,
        Account.__table__.insert().values(
            id=user_id,
            email=email,
            password_hash=PasswordHasher().hash(PASSWORD),
            display_name="原邮箱账号",
        ),
    )

    route = f"{API}/auth"
    result = client.post(
        f"{route}/login", json={"email": email, "password": PASSWORD, "transport": "bearer"}
    )
    assert result.status_code == 200 and result.json()["account"]["id"] == str(user_id)
    assert result.json()["account"]["username"] is None
    username = f"legacy_{uuid4().hex[:12]}"
    configured = client.put(
        f"{route}/credentials",
        json={
            "username": username,
            "current_password": PASSWORD,
        },
        headers=session_headers(result),
    )
    assert configured.status_code == 200
    assert configured.json()["account"]["id"] == str(user_id)
    assert client.get(f"{route}/session", headers=session_headers(result)).status_code == 401
    assert (
        client.post(
            f"{route}/login", json={"identifier": username, "password": PASSWORD}
        ).status_code
        == 200
    )


def test_wechat_sign_in_session_rotation_and_explicit_binding(client, monkeypatch):
    open_id = f"wx-test-{uuid4().hex}"
    codes = {
        "visitor-code": open_id,
        "set-password": open_id,
        "other-wechat": open_id + "-other",
        "recover-password": open_id,
        "repeat-code": open_id,
        "conflict-code": open_id,
        "bind-code": open_id + "-second",
        "after-bind-code": open_id + "-second",
    }

    async def exchange(request):
        assert request.method == "GET" and request.url.host == "api.weixin.qq.com"
        assert request.url.path == "/sns/jscode2session"
        assert request.url.params["appid"] == WECHAT_FIXTURE_APP_ID
        assert request.url.params["grant_type"] == "authorization_code"
        code = request.url.params["js_code"]
        if code not in codes:
            return httpx2.Response(200, json={"errcode": 40029})
        return httpx2.Response(200, json={"openid": codes.pop(code), "session_key": "test-only"})

    async_client = httpx2.AsyncClient
    monkeypatch.setattr(
        "app.accounts.wechat.httpx2.AsyncClient",
        lambda **options: async_client(transport=httpx2.MockTransport(exchange), **options),
    )
    route = f"{API}/auth"
    guest = client.post(f"{route}/guest", json={"transport": "bearer"})
    previous = session_headers(guest)
    reading = create_reading(client, "tarot", {}, previous).json()["id"]
    wechat = client.post(f"{route}/wechat", headers=previous, json={"code": "visitor-code"})
    assert wechat.status_code == 200, wechat.text
    wechat_user = wechat.json()["account"]
    assert wechat_user["id"] == guest.json()["account"]["id"]
    assert (
        wechat_user["wechat_linked"]
        and not wechat_user["is_guest"]
        and wechat_user["email"] is None
    )
    username = wechat_user["username"]
    assert re.fullmatch(r"wx_[0-9a-f]{20}", username)
    assert not wechat_user["password_set"]
    assert client.get(f"{route}/session", headers=previous).status_code == 401
    assert (
        client.get(f"{API}/readings/{reading}", headers=session_headers(wechat)).status_code == 200
    )
    repeat = client.post(f"{route}/wechat", json={"code": "repeat-code"})
    assert repeat.json()["account"]["id"] == wechat_user["id"]
    assert repeat.json()["account"]["username"] == username
    assert client.post(f"{route}/wechat", json={"code": "repeat-code"}).status_code == 401

    owner = headers_for(client, email=f"{uuid4().hex}@example.com")
    assert (
        client.post(
            f"{route}/wechat/bind", headers=owner, json={"code": "conflict-code"}
        ).status_code
        == 409
    )
    bound = client.post(f"{route}/wechat/bind", headers=owner, json={"code": "bind-code"})
    assert bound.status_code == 200 and bound.json()["wechat_linked"]
    assert (
        client.post(f"{route}/wechat", json={"code": "after-bind-code"}).json()["account"]["id"]
        == bound.json()["id"]
    )

    assert (
        client.post(f"{route}/register", json={"username": username, "password": PASSWORD}, headers=session_headers(wechat)).status_code
        == 409
    )
    assert (
        client.put(
            f"{route}/credentials",
            json={"password": PASSWORD, "wechat_code": "other-wechat"},
            headers=session_headers(wechat),
        ).status_code
        == 403
    )
    upgraded = client.put(
        f"{route}/credentials",
        json={"password": PASSWORD, "wechat_code": "set-password"},
        headers=session_headers(wechat),
    )
    assert upgraded.status_code == 200, upgraded.text
    assert upgraded.json()["account"]["id"] == wechat_user["id"]
    assert (
        upgraded.json()["account"]["wechat_linked"] and upgraded.json()["account"]["email"] is None
    )
    assert client.get(f"{route}/session", headers=session_headers(wechat)).status_code == 401

    web = client.post(f"{route}/login", json={"identifier": username, "password": PASSWORD})
    assert web.status_code == 200 and web.json()["account"]["id"] == wechat_user["id"]
    assert client.get(f"{API}/readings/{reading}").status_code == 200
    assert (
        client.post(
            f"{API}/ai/conversations",
            headers={"Origin": ORIGIN},
            json={"role": "tarot", "reading_id": reading},
        ).status_code
        == 201
    )
    new_password = "wechat-recovery-test-password"
    reset = client.put(
        f"{route}/credentials",
        json={"password": new_password, "wechat_code": "recover-password"},
        headers=session_headers(upgraded),
    )
    assert reset.status_code == 200
    assert client.get(f"{route}/session").status_code == 401
    assert (
        client.post(
            f"{route}/login", json={"identifier": username, "password": new_password}
        ).status_code
        == 200
    )


def test_concurrent_wechat_sign_ins_and_legacy_users_get_a_unique_stable_username(client, monkeypatch):
    reserved = uuid4().hex[:20]
    register_user(client, "wx_" + reserved)
    allocated, legacy = (uuid4().hex[:20] for _ in range(2))
    candidates = iter([reserved, allocated, legacy])
    monkeypatch.setattr("app.accounts.router.token_hex", lambda size: next(candidates))
    open_id = "wx-concurrent-" + uuid4().hex

    async def exchange(_, code):
        return open_id

    monkeypatch.setattr("app.accounts.wechat.exchange_code", exchange)
    route = f"{API}/auth/wechat"
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(lambda code: client.post(route, json={"code": code}), ["first", "second"])
    assert first.status_code == second.status_code == 200
    account = first.json()["account"]
    assert account == second.json()["account"]
    assert account["username"] == "wx_" + allocated

    execute_in_test_db(client, update(Account).where(Account.id == UUID(account["id"])).values(username=None))
    reopened = client.post(route, json={"code": "legacy"})
    assert reopened.status_code == 200
    assert reopened.json()["account"] == {**account, "username": "wx_" + legacy}
    assert client.post(route, json={"code": "reopen"}).json()["account"] == reopened.json()["account"]


def test_wechat_only_account_binds_email_and_signs_into_web_without_password(client, monkeypatch):
    open_id = f"wx-email-{uuid4().hex}"
    codes = {"sign-in": open_id, "other-account": open_id + "-other", "bind-email": open_id}

    async def exchange(_, code):
        return codes.pop(code)

    monkeypatch.setattr("app.accounts.wechat.exchange_code", exchange)
    auth = f"{API}/auth"
    signed_in = client.post(f"{auth}/wechat", json={"code": "sign-in"})
    assert signed_in.status_code == 200 and not signed_in.json()["account"]["password_set"]
    account = signed_in.json()["account"]
    headers = session_headers(signed_in)
    reading = create_reading(client, "tarot", {}, headers).json()["id"]
    email = f"{uuid4().hex}@example.com"
    code = request_code(client, email, "bind_email", headers=headers)
    payload = {"email": email, "code": code}

    missing = client.post(f"{auth}/email/bind", headers=headers, json=payload)
    assert missing.status_code == 422
    mismatch = client.post(f"{auth}/email/bind", headers=headers, json={**payload, "wechat_code": "other-account"})
    assert mismatch.status_code == 403
    bound = client.post(f"{auth}/email/bind", headers=headers, json={**payload, "wechat_code": "bind-email"})
    assert bound.status_code == 200, bound.text
    assert bound.json()["email"] == email and bound.json()["id"] == account["id"]
    assert not codes

    reset_code = request_code(client, email, "reset_password")
    route = f"{auth}/email/login"
    assert client.post(route, json={"email": email, "code": reset_code}).status_code == 401
    login_code = request_code(client, email.upper(), "email_login")
    response = client.post(route, json={"email": email, "code": login_code})
    assert response.status_code == 200, response.text
    assert response.json()["account"] == {**account, "email": email}
    assert response.json()["access_token"] is None and "HttpOnly" in response.headers["set-cookie"]
    assert client.get(f"{API}/readings/{reading}").status_code == 200
    assert client.get(f"{auth}/session", headers=headers).json()["id"] == account["id"]
    assert client.post(route, json={"email": email, "code": login_code}).status_code == 401


def test_email_login_does_not_register_accounts_or_accept_codes_after_address_is_moved(client):
    email = f"{uuid4().hex}@example.com"
    auth = f"{API}/auth"
    route = f"{auth}/email/login"
    account_ids = existing_account_ids(client)
    response = client.post(f"{route}/code", json={"email": email})
    assert response.status_code == 200
    assert response.json() == {"cooldown": 30, "expires_in": 300}
    assert (email, "email_login") not in client.app.state.test_mail
    assert client.post(route, json={"email": email, "code": "123456"}).status_code == 401
    assert set(existing_account_ids(client)) == set(account_ids)

    email = f"{uuid4().hex}@example.com"
    owner = UUID(register_user(client).json()["account"]["id"])
    second = UUID(register_user(client).json()["account"]["id"])
    execute_in_test_db(client, update(Account).where(Account.id == owner).values(email=email))
    code = request_code(client, email, "email_login")
    execute_in_test_db(client, update(Account).where(Account.id == owner).values(email=None))
    execute_in_test_db(client, update(Account).where(Account.id == second).values(email=email))
    assert client.post(route, json={"email": email, "code": code}).status_code == 401
    assert client.get(f"{auth}/session").status_code == 401


def test_core_endpoints_and_concurrent_idempotency(client, monkeypatch, question_model):
    owner = headers_for(client)
    draw = rules.draw_tarot
    calls = []

    def counted_draw(*args, **kwargs):
        calls.append(args)
        return draw(*args, **kwargs)

    monkeypatch.setattr(rules, "draw_tarot", counted_draw)
    payload = {"spread_id": "timeline", "question": "接下来怎么做？"}
    key = uuid4().hex
    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [
            pool.submit(create_reading, client, "tarot", payload, owner, key) for _ in range(2)
        ]
        first, second = [response.result() for response in requests]
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert len(calls) == 1
    saved = first.json()
    assert saved["snapshot"]["input_source"] == "自动抽牌"
    assert {entry["path"] for entry in saved["snapshot"]["evidence"]} == {"/action", "/cards/0", "/cards/1", "/cards/2"}
    assert saved["result"]["spread_reading"]
    assert client.get(f"{API}/readings/{saved['id']}", headers=owner).json() == saved
    assert create_reading(client, "tarot", {}, owner, key).status_code == 409
    assert len(client.get(f"{API}/tarot/cards").json()) == 78
    assert len(client.get(f"{API}/zodiac").json()) == 12
    assert client.get(f"{API}/fortune/aries", params={"day": "2024-01-09"}).json()["content_kind"] == "transit_theme"
    assert create_reading(client, "oracle", {}, owner).json()["result"]["verse"]
    assert (
        create_reading(client, "liuyao", {"lines": [7] * 6}, owner).json()["result"]["hexagram"]
        == "乾"
    )
    assert (
        create_reading(client, "bazi", {"birth": BIRTH}, owner).json()["result"]["day_master"]
        == "癸"
    )
    assert client.get(f"{API}/readings/daily-tarot", headers=owner).json() is None
    first_daily = client.post(f"{API}/readings/daily-tarot", headers=owner)
    assert first_daily.json() == client.get(f"{API}/readings/daily-tarot", headers=owner).json()
    assert first_daily.json()["result"]["cards"][0]["position"] == "今日"
    date = first_daily.json()["request_data"]["date"]
    assert first_daily.json()["snapshot"]["configuration"]["timezone"] == "Etc/GMT-8"
    assert first_daily.json() == client.post(f"{API}/readings/daily-tarot?day={date}", headers=owner).json()
    assert first_daily.json() == client.post(f"{API}/readings/daily-tarot", headers=owner).json()


def test_old_reading_replays_without_using_current_tarot_catalog(client, monkeypatch):
    owner, outsider = (session_headers(register_user(client)) for _ in range(2))
    key = uuid4().hex
    old = create_reading(client, "tarot", {}, owner, key).json()
    old_result = {k: v for k, v in old["result"].items() if k != "spread_reading"}
    execute_in_test_db(
        client, update(Reading).where(Reading.id == UUID(old["id"])).values(
            snapshot=None, rules_version="tarot-legacy", result=old_result,
        ),
    )

    def unavailable(*args, **kwargs):
        raise AssertionError("A saved reading must not be recalculated")

    monkeypatch.setattr(rules, "draw_tarot", unavailable)
    url = f"{API}/readings/{old['id']}"
    response = client.get(url, headers=owner).json()
    assert response["snapshot"] is None
    assert response["rules_version"] == "tarot-legacy"
    assert response["result"] == old_result
    assert create_reading(client, "tarot", {}, owner, key).json() == response
    assert client.get(url, headers=outsider).status_code == 404


def test_reading_summary_filters_omit_private_details_and_paginate(client, question_model):
    owner, outsider = (session_headers(register_user(client)) for _ in range(2))
    query = "记录列表 " + uuid4().hex
    first = create_reading(client, "book", {"question": query}, owner).json()
    second = create_reading(client, "tarot", {"question": query}, owner).json()
    detail = f"{API}/readings/{second['id']}"
    saved = client.put(detail, headers=owner, json={"note": "私人笔记", "saved": True})
    assert saved.status_code == 200
    url = f"{API}/readings/summaries"
    reply = client.get(url, headers=owner, params={"search": query, "limit": 1})
    assert reply.status_code == 200, reply.text
    page = reply.json()
    assert page["next_offset"] == 1 and [row["id"] for row in page["items"]] == [second["id"]]
    assert set(page["items"][0]) == {
        "id", "kind", "title", "summary", "saved", "date", "study_chapter", "rules_version", "created_at",
        "input_source", "profile_name",
    }
    next_page = client.get(url, headers=owner, params={"search": query, "limit": 1, "offset": 1}).json()
    assert [row["id"] for row in next_page["items"]] == [first["id"]]
    params = {"search": query, "kind": "tarot", "saved": "true",
              "day": second["created_at"][:10], "timezone": "UTC"}
    assert [row["id"] for row in client.get(url, headers=owner, params=params).json()["items"]] == [second["id"]]
    assert client.get(url, headers=outsider, params=params).json()["items"] == []


def test_fortune_period_boundaries_and_published_editions(client, monkeypatch):
    from app.readings import fortune, router

    time = datetime.fromisoformat("2026-11-29T16:30:00+00:00")
    monkeypatch.setattr(router, "utc_now", lambda: time)
    path = f"{API}/fortune/aries"
    shanghai = client.get(path, params={"period": "week", "timezone": "Asia/Shanghai"}).json()
    western = client.get(path, params={"period": "week", "timezone": "America/Los_Angeles"}).json()
    assert (shanghai["start_date"], shanghai["end_date"]) == ("2026-11-30", "2026-12-06")
    assert (western["start_date"], western["end_date"]) == ("2026-11-23", "2026-11-29")
    assert shanghai["availability"] == "published" and western["availability"] == "reference"
    assert western["cultural"]["color_hex"] and western["content_kind"] == "transit_theme"
    daily = client.get(path, params={"period": "today"}).json()
    tomorrow = client.get(path, params={"period": "tomorrow"}).json()
    assert daily["start_date"] == "2026-11-30" and tomorrow["start_date"] == "2026-12-01"
    assert daily["summary"] != tomorrow["summary"] and len(daily["sections"]) == 9
    assert client.get(path, params={"day": "2026-12-31", "period": "tomorrow"}).json()["date"] == "2027-01-01"
    assert client.get(path, params={"day": "2028-02-02", "period": "month"}).json()["end_date"] == "2028-02-29"
    assert client.get(path, params={"timezone": "Not/AnIanaZone"}).status_code == 422

    edition_key = ("aries", "day", date(2026, 11, 30))
    previous = fortune.EDITIONS[edition_key]
    draft = {**previous[0][1], "revision": 2, "sections": {**previous[0][1]["sections"], "general": "未发布文案"}}
    future = time + timedelta(hours=2)
    monkeypatch.setitem(fortune.EDITIONS, edition_key, [*previous, (future, draft)])
    assert client.get(path).json()["summary"] == daily["summary"]
    assert client.get(path, params={"revision": 2}).json()["availability"] == "missing"
    monkeypatch.setattr(router, "utc_now", lambda: future)
    assert client.get(path).json()["summary"] == "未发布文案"
    pinned = client.get(path, params={"day": "2026-11-30", "revision": 1}).json()
    assert pinned["summary"] == daily["summary"]
    assert pinned["revision"] == 1 and pinned["primary_topic"] == "work"
    assert client.get(path, params={"day": "2026-12-02"}).json()["previous_published_start"] == "2026-12-01"

    headers = session_headers(register_user(client))
    target = {"category": "fortune", "view": "fortune", "sign": "aries", "period": "tomorrow",
              "date": "2026-12-01", "timezone": "Asia/Shanghai", "revision": 1}
    url = f"{API}/me/favorites"
    assert client.put(url, json={"target": target, "title": "白羊座 12 月 1 日"}, headers=headers).status_code == 204
    restored = client.get(url, headers=headers).json()[0]["target"]
    assert all(restored[key] == value for key, value in target.items())
    assert client.get(path, params={
        "day": "2026-11-30", "period": restored["period"], "timezone": restored["timezone"], "revision": restored["revision"],
    }).json()["start_date"] == restored["date"]


def test_fortune_rollout_covers_each_sign_and_period(client, monkeypatch):
    from app.readings import router

    time = datetime.fromisoformat("2026-12-02T12:00:00+08:00")
    monkeypatch.setattr(router, "utc_now", lambda: time)
    signs = [item["id"] for item in client.get(f"{API}/zodiac").json()]
    summaries = set()
    for sign in signs:
        for period in ("today", "tomorrow", "week", "month", "year"):
            result = client.get(f"{API}/fortune/{sign}", params={"period": period}).json()
            assert result["availability"] == "published" and result["basis"] and result["action"]
            assert {part["id"] for part in result["sections"]} == {
                "general", "work", "study", "love", "single", "partner", "wealth", "health", "social",
            }
            if period in ("week", "month", "year"):
                assert len(result["review_points"]) == (2 if period == "year" else 1)
                assert all(point["label"] and point["content"] for point in result["review_points"])
            summaries.add(result["summary"])
    assert len(signs) == 12 and len(summaries) == 60


def test_fortune_new_edition_and_zone_rollover(client, monkeypatch):
    from app.readings import router

    path = f"{API}/fortune/aries"
    before = datetime.fromisoformat("2026-12-01T15:59:59+00:00")
    monkeypatch.setattr(router, "utc_now", lambda: before)
    params = {"period": "tomorrow", "timezone": "Asia/Shanghai"}
    shanghai = client.get(path, params=params).json()
    assert shanghai["date"] == "2026-12-02" and shanghai["availability"] == "published"
    pending = client.get(path, params={**params, "day": "2026-12-02"}).json()
    assert pending["date"] == "2026-12-03" and pending["availability"] == "reference"
    assert pending["previous_published_start"] == "2026-12-02"
    monkeypatch.setattr(router, "utc_now", lambda: before + timedelta(seconds=1))
    assert client.get(path, params=params).json()["availability"] == "published"
    assert client.get(path, params=params).json()["date"] == "2026-12-03"
    assert client.get(path, params={**params, "timezone": "America/Los_Angeles"}).json()["date"] == "2026-12-02"

    edition = {"day": "2026-12-01", "timezone": "Asia/Shanghai"}
    latest = client.get(path, params=edition).json()
    historical = client.get(path, params={**edition, "revision": 1}).json()
    assert latest["revision"] == 2 and historical["revision"] == 1
    assert latest["action"] != historical["action"]


def test_fortune_reference_fills_daily_sections_and_tracks_actual_month_and_year_phase(client, monkeypatch):
    from app.readings import router

    route = f"{API}/fortune/taurus"
    now = datetime.fromisoformat("2026-12-05T09:00:00+08:00")
    monkeypatch.setattr(router, "utc_now", lambda: now)
    today = client.get(route).json()
    tomorrow = client.get(route, params={"period": "tomorrow"}).json()
    aries = client.get(f"{API}/fortune/aries").json()
    for reading in (today, tomorrow, aries):
        assert reading["availability"] == "reference"
        assert {item["id"] for item in reading["sections"]} == {
            "general", "work", "study", "single", "partner", "wealth", "health",
        }
        assert all(len(item["content"]) >= 18 for item in reading["sections"])
        assert all(reading["cultural"].get(key) for key in ("color_hex", "number", "flower", "stone"))
        assert 1 <= reading["overall_stars"] <= 5 and reading["date"] in reading["basis"]
    assert len({item["action"] for item in (today, tomorrow, aries)}) == 3
    assert today["sections"] != tomorrow["sections"]
    assert client.get(route, params={"platform": "mp-weixin"}).json() == today
    assert client.get(route, params={"period": "month"}).json()["stage"]["key"] == "opening"
    assert client.get(route, params={"period": "year"}).json()["stage"]["key"] == "closing"
    now = datetime.fromisoformat("2026-12-17T09:00:00+08:00")
    midpoint = client.get(route, params={"period": "month"}).json()["stage"]
    assert midpoint["key"] == "midway" and midpoint["elapsed"] == 17
    now = datetime.fromisoformat("2026-12-28T09:00:00+08:00")
    closing = client.get(route, params={"period": "month"}).json()["stage"]
    assert closing["key"] == "closing" and closing["advice"] != midpoint["advice"]


def test_fortune_deep_read_rechecks_the_server_result_and_rejects_changed_stage(client, monkeypatch):
    from app.readings import router

    now = datetime.fromisoformat("2026-12-05T09:00:00+08:00")
    monkeypatch.setattr(router, "utc_now", lambda: now)
    forecast = client.get(f"{API}/fortune/taurus", params={"period": "month"}).json()
    owner = session_headers(register_user(client))
    route = f"{API}/readings/guide"
    payload = {"subject": "fortune", "sign": "taurus", "day": forecast["anchor"], "period": "month",
               "content_version": forecast["content_version"], "stage_key": forecast["stage"]["key"]}
    key = uuid4().hex
    headers = {**owner, "Idempotency-Key": key}
    assert client.post(route, headers=headers, json={**payload, "summary": "伪造运势"}).status_code == 422
    saved = client.post(route, headers=headers, json=payload)
    assert saved.status_code == 200, saved.text
    snapshot = saved.json()["snapshot"]
    evidence = {item["label"]: item["value"] for item in snapshot["evidence"]}
    assert evidence["太阳星座"] == "金牛座" and "刚开始" in evidence["周期与阶段"]
    assert evidence["星历依据"] == forecast["basis"]
    assert all(label in evidence for label in ("事业与学业", "感情", "财运", "健康"))
    now = datetime.fromisoformat("2026-12-17T09:00:00+08:00")
    assert client.post(route, headers=headers, json=payload).json()["id"] == saved.json()["id"]
    assert client.post(route, headers={**owner, "Idempotency-Key": uuid4().hex}, json=payload).status_code == 409

def test_daily_tarot_reads_the_requested_day_and_account_across_midnight(client, monkeypatch):
    from app.readings import router

    before = datetime.fromisoformat("2026-11-30T15:59:59+00:00")
    monkeypatch.setattr(router, "utc_now", lambda: before)
    owner = session_headers(register_user(client))
    other = session_headers(register_user(client))
    path = f"{API}/readings/daily-tarot"
    first = client.post(path, headers=owner).json()
    assert first["request_data"]["date"] == "2026-11-30"
    daily_text = first["result"]["daily_text"]
    assert daily_text["insight"] == first["result"]["cards"][0]["meaning"]
    assert daily_text["action"] and len(daily_text["topics"]) == 3
    assert first["snapshot"]["configuration"]["content_version"] == daily_text["version"]
    assert client.post(path, headers=owner).json() == first
    monkeypatch.setattr(router, "utc_now", lambda: before + timedelta(seconds=1))
    assert client.get(path, headers=owner).json() is None
    existing = client.get(path, params={"day": "2026-11-30"}, headers=owner)
    assert existing.json() == first and existing.headers["cache-control"] == "private, no-store"
    assert client.get(path, params={"timezone": "America/Los_Angeles"}, headers=owner).json() is None
    assert client.get(path, params={"day": "2026-11-30"}, headers=other).json() is None
    assert client.post(path, headers=owner, params={"day": "2026-11-30"}).json() == first
    new = client.post(path, headers=owner).json()
    assert new["id"] != first["id"] and new["request_data"]["date"] == "2026-12-01"
    assert client.get(path, params={"day": "2026-12-01", "timezone": "America/Los_Angeles"}, headers=owner).json() == new


def test_daily_participation_counts_completed_members_in_the_local_day(client, monkeypatch):
    from app.readings import router

    existing = existing_account_ids(client)
    owner, other, demo = (register_user(client) for _ in range(3))
    guest = client.post(f"{API}/auth/guest", json={"transport": "bearer"})
    state = client.app.state
    state.settings = state.settings.model_copy(update={
        "participation_min_accounts": 2, "commerce_demo_account_ids": (UUID(demo.json()["account"]["id"]),),
        "participation_excluded_account_ids": existing,
    })
    before = datetime.fromisoformat("2041-12-01T15:59:59+00:00")
    now = before
    monkeypatch.setattr(router, "utc_now", lambda: now)
    path = f"{API}/readings/daily-tarot"
    aggregate = path + "/participation"

    def flip(session, **params):
        response = client.post(path, headers=session_headers(session), params=params)
        assert response.status_code == 200, response.text
        item = response.json()
        execute_in_test_db(client, update(Reading).where(Reading.id == UUID(item["id"])).values(created_at=now))
        return item["id"]

    assert client.get(aggregate).json() is None
    first = flip(owner)
    assert client.post(path, headers=session_headers(owner)).json()["id"] == first
    assert flip(owner, timezone="Pacific/Kiritimati") == first
    assert client.get(path, headers=session_headers(other)).json() is None
    flip(guest)
    flip(demo)
    assert client.get(aggregate).json() is None
    flip(other)
    visible = client.get(aggregate)
    assert visible.headers["cache-control"] == "no-store"
    assert visible.json() == {"accounts": 2, "day": "2041-12-01", "timezone": "Etc/GMT-8"}
    now = before + timedelta(seconds=1)
    assert client.get(aggregate).json() is None
    assert client.get(aggregate, params={"timezone": "UTC"}).json() is None
    assert client.get(aggregate, params={"timezone": "Invalid/Timezone"}).status_code == 422


def test_fortune_favorites_keep_the_original_period(client):
    headers = session_headers(register_user(client))
    path = f"{API}/me/favorites"
    target = {"category": "fortune", "view": "fortune", "date": "2026-11-30", "sign": "aries"}
    for period in (None, "today", "week", "month"):
        assert client.put(path, headers=headers, json={"title": "白羊座运势", "target": {**target, "period": period}}).status_code == 204
    saved = client.get(path, headers=headers).json()
    assert len(saved) == 3 and {item["target"]["period"] for item in saved} == {None, "week", "month"}


def test_account_favorites_dedupe_migration_and_mark_deleted_targets(client):
    owner, outsider = (session_headers(register_user(client)) for _ in range(2))
    reading_id = create_reading(client, "tarot", {}, owner).json()["id"]
    endpoint = f"{API}/me/favorites"
    value = {"target": {"category": "reading", "id": reading_id}, "title": "塔罗结果"}
    assert client.put(endpoint, headers=outsider, json=value).status_code == 404
    for _ in range(2):
        assert client.put(endpoint, headers=owner, json={**value, "migrate": True}).status_code == 204
    assert client.get(endpoint, headers=outsider).json() == []
    items = client.get(endpoint, headers=owner).json()
    assert len(items) == 1 and items[0]["available"]
    assert client.put(endpoint, headers=owner, json={**value, "active": False}).status_code == 204
    assert client.put(endpoint, headers=owner, json={**value, "migrate": True}).status_code == 204
    assert client.get(endpoint, headers=owner).json() == []
    assert client.put(endpoint, headers=owner, json=value).status_code == 204
    assert client.delete(f"{API}/readings/{reading_id}", headers=owner).status_code == 204
    assert client.get(endpoint, headers=owner).json()[0]["available"] is False
    assert client.put(endpoint, headers=owner, json={**value, "active": False}).status_code == 204


def test_liuyao_saved_chart_preserves_cast_time_and_validates_coins(client):
    owner = headers_for(client)
    key = uuid4().hex
    launch = {
        "lines": [7, 8, 7, 8, 9, 7], "method": "coins", "topic": "money",
        "cast_at": "2024-04-21T04:00:00Z", "timezone": "Asia/Shanghai", "day_boundary": "midnight",
        "coins": [[2, 2, 3], [2, 3, 3], [2, 2, 3], [2, 3, 3], [3, 3, 3], [2, 2, 3]],
    }
    first = create_reading(client, "liuyao", launch, owner, key)
    assert first.status_code == 200, first.text
    saved = first.json()
    assert saved["result"]["coins"] == launch["coins"]
    assert saved["result"]["analysis"]["focus"]["positions"] == [2, 4]
    assert saved["snapshot"]["configuration"]["timezone"] == "Asia/Shanghai"
    assert create_reading(client, "liuyao", launch, owner, key).json() == saved
    assert create_reading(client, "liuyao", {**launch, "day_boundary": "late_zi"}, owner, key).status_code == 409
    assert create_reading(client, "liuyao", {**launch, "coins": [[3, 3, 3]] * 6}, owner).status_code == 422
    example = client.get(f"{API}/readings/liuyao/example").json()
    assert example["analysis"] == saved["result"]["analysis"]


def test_zodiac_sun_near_equinox_with_day_minute_and_exact_clock(client):
    url = f"{API}/zodiac/sun"
    birth = {"year": 2024, "month": 3, "day": 20, "timezone": "Asia/Shanghai"}
    # HKO's 2024 almanac records the equinox at 11:06 local time.
    for clock, precision, expected in (
        (None, "minute", ["pisces", "aries"]),
        ("11:05", "minute", ["pisces"]),
        ("11:06", "minute", ["pisces", "aries"]),
        ("11:07", "minute", ["aries"]),
        ("11:06:40", "second", ["aries"]),
    ):
        reply = client.post(url, json={"birth": {**birth, "birth_time": clock}, "time_precision": precision})
        assert reply.status_code == 200, reply.text
        assert reply.json()["signs"] == expected
        assert reply.json()["zodiac"] == "tropical"
    in_utc = client.post(url, json={"birth": {**birth, "timezone": "UTC", "birth_time": "03:07"}}).json()
    assert in_utc["signs"] == ["aries"]
    missing = client.post(url, json={"birth": {"year": 2024, "month": 11, "day": 3,
                                              "birth_time": "01:30", "timezone": "America/New_York"}})
    assert missing.json()["error"]["code"] == "repeated_birth_time"
    signs = client.get(f"{API}/zodiac").json()
    assert len(signs) == len({item["id"] for item in signs}) == 12
    assert all(item["editorial_version"] for item in signs)


def test_almanac_and_auspicious_have_stable_page_and_exclusion_sources(client):
    base = f"{API}/calendar"
    almanac = client.get(base + "/almanac", params={"day": "2024-02-29"})
    assert almanac.status_code == 200, almanac.text
    day = almanac.json()
    assert day["day_pillar"] == "癸亥"
    assert day["duty"] == {"name": "勾陈", "type": "黑道", "fortune": "凶"}
    assert day["source"]["version"]
    assert len(day["hours"]) == 13
    assert (day["hours"][0]["start"], day["hours"][-1]["end"]) == ("00:00", "23:59")
    assert day["yi"] and day["ji"] and day["directions"]
    query = {"start": "2024-02-01", "end": "2024-02-29", "activity": "出行", "weekends_only": True, "limit": 1}
    reply = client.get(base + "/auspicious", params=query)
    assert reply.status_code == 200, reply.text
    first = reply.json()
    assert first["total"] == 2 and first["next_offset"] == 1
    assert first["status"] == "matched"
    assert first["query"] == {key: value for key, value in query.items() if key != "limit"}
    assert first["source"] == day["source"]
    assert first["items"][0]["date"] == "2024-02-17" and first["items"][0]["matched"][-1] == "周末"
    assert sum(first["excluded"].values()) + first["total"] == 29
    assert len({row["date"] for row in first["exclusions"]}) == 27
    assert {row["reason"] for row in first["exclusions"]} == {"weekday", "taboo", "not_listed"}
    assert {"date": "2024-02-18", "reason": "taboo", "evidence": "日忌列有「出行」"} in first["exclusions"]
    second = client.get(base + "/auspicious", params={**query, "offset": 1}).json()
    assert second["items"][0]["date"] == "2024-02-24" and second["next_offset"] is None
    assert second["exclusions"] == first["exclusions"]
    candidate = client.get(base + "/almanac", params={"day": first["items"][0]["date"], "include_hours": False}).json()
    assert "出行" in candidate["yi"] and "出行" not in candidate["ji"]
    assert candidate["source"] == first["source"]
    assert client.get(base + "/auspicious", params=query).json() == first
    none = client.get(base + "/auspicious", params={**query, "end": "2024-02-01"}).json()
    assert none["items"] == [] and none["excluded"]["weekday"] == 1
    assert none["status"] == "empty"
    assert none["exclusions"] == [{"date": "2024-02-01", "reason": "weekday", "evidence": "公历星期一至星期五"}]
    assert client.get(base + "/auspicious", params={**query, "end": "2025-02-01"}).status_code == 422


def test_almanac_summary_at_calendar_boundaries_and_holiday_coverage(client):
    base = f"{API}/calendar"

    def summary(day):
        response = client.get(base + "/almanac", params={"day": day, "include_hours": False})
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["date"] == day and result["hours"] == []
        assert result["source"]["timezone"] == "UTC+08:00"
        assert result["source"]["rule_version"].endswith("-day-sect1")
        return result

    leap = summary("2023-03-22")
    assert leap["leap_month"] and leap["lunar"] == "闰二月初一"
    previous, lichun = summary("2024-02-03"), summary("2024-02-04")
    assert (previous["year_pillar"], previous["month_pillar"]) == ("癸卯", "乙丑")
    assert (lichun["year_pillar"], lichun["month_pillar"], lichun["term"]) == ("甲辰", "丙寅", "立春")
    assert [summary(day)["day_pillar"] for day in ("2026-12-31", "2027-01-01")] == ["己卯", "庚辰"]

    covered = client.get(base + "/day", params={"day": "2027-01-01", "timezone": "America/Los_Angeles"}).json()
    uncovered = client.get(base + "/day", params={"day": "2024-01-01", "timezone": "America/Los_Angeles"}).json()
    assert covered["holiday"] == {"name": "元旦", "kind": "holiday"}
    assert uncovered["holiday"] is None and uncovered["holiday_source"] is None
    assert covered["holiday_sources"] == uncovered["holiday_sources"]
    assert [item["year"] for item in covered["holiday_sources"]] == [2025, 2026, 2027]
    assert covered["holiday_sources"][-1]["url"] == covered["holiday_source"]["url"]


def test_calendar_timeline_keeps_utc_identity_across_days_and_months(client):
    route = f"{API}/calendar"

    def month(year, value, zone):
        response = client.get(route + "/month", params={"year": year, "month": value, "timezone": zone, "timeline": True})
        assert response.status_code == 200, response.text
        return response.json()["events"]

    shanghai = month(2026, 11, "Asia/Shanghai")
    western = month(2026, 11, "America/Los_Angeles")
    assert {event["kind"] for event in shanghai} == {"phase", "term", "ingress", "station", "aspect"}
    assert len({event["id"] for event in shanghai}) == len(shanghai)
    venus = next(event for event in shanghai if event["name"] == "金星恢复顺行")
    counterpart = next(event for event in western if event["id"] == venus["id"])
    assert venus["date"] == "2026-11-14" and counterpart["date"] == "2026-11-13"
    assert counterpart["utc"] == venus["utc"]
    assert venus in client.get(route + "/day", params={"day": venus["date"], "timeline": True}).json()["events"]
    assert all(event["kind"] in ("term", "phase") for event in client.get(route + "/day", params={"day": venus["date"]}).json()["events"])

    east = month(2024, 3, "America/New_York")
    assert {event["local"][-6:] for event in east} == {"-05:00", "-04:00"}
    february = month(2024, 2, "America/New_York")
    leap = client.get(route + "/day", params={"day": "2024-02-29", "timezone": "America/New_York", "timeline": True}).json()
    assert leap["events"] == [event for event in february if event["date"] == leap["date"]]
    assert {event["id"] for event in east}.isdisjoint(event["id"] for event in february)


def test_content_publish_schedule_rollback_and_anonymous_task_summary(client, monkeypatch):
    from app import content_ops

    editor = register_user(client)
    user = session_headers(register_user(client))
    headers = session_headers(editor)
    settings = client.app.state.settings
    client.app.state.settings = settings.model_copy(update={"content_editor_account_ids": (UUID(editor.json()["account"]["id"]),)})
    now = datetime.fromisoformat("2026-12-03T04:00:00+00:00")
    monkeypatch.setattr(content_ops, "utc_now", lambda: now)
    base = f"{API}/content"
    key = "aries.day.2026-12-03"
    drafts = f"{base}/drafts/fortune/{key}"
    live = f"{base}/placements/fortune/{key}"
    fortune = f"{API}/fortune/aries?day=2026-12-03"
    body = {"title": "合成发布一", "text": "合成正文", "source": "合成测试", "platform": "h5", "asset_version": "qa-v1"}
    assert client.post(drafts, json=body, headers=user).status_code == 403
    first = client.post(drafts, json=body, headers=headers).json()["revision"]
    raw = f"{base}/revisions/{first}"
    assert client.get(live).json()["item"] is None
    assert client.get(f"{raw}/preview", headers=user).status_code == 403
    assert client.get(f"{raw}/preview", headers=headers).json()["content"]["asset_version"] == "qa-v1"
    assert client.put(f"{raw}/publish", json={}, headers=headers).status_code == 200
    assert client.get(fortune).json()["action"] == body["title"]
    assert client.get(fortune + "&platform=mp-weixin").json()["action"] != body["title"]
    second = client.post(drafts, json={**body, "title": "合成发布二"}, headers=headers).json()["revision"]
    start = now + timedelta(minutes=2)
    assert client.put(f"{base}/revisions/{second}/publish", json={"effective_at": start.isoformat()}, headers=headers).status_code == 200
    assert client.get(live).json()["item"]["revision"] == first
    now = start
    assert client.get(live).json()["item"]["revision"] == second
    assert client.get(fortune + f"&content_revision={first}").json()["action"] == body["title"]
    rolled = client.post(f"{raw}/rollback", headers=headers).json()
    assert rolled["rollback_of"] == first and client.get(live).json()["item"]["revision"] == rolled["revision"]
    assert client.post(f"{base}/revisions/{rolled['revision']}/withdraw", headers=headers).status_code == 201
    assert client.get(live).json()["item"] is None
    assert client.get(f"{base}/placements/fortune?key={key}").json() == {"items": {}}
    assert client.get(fortune + f"&content_revision={first}").json()["action"] == body["title"]

    events = f"{base}/home-events"
    journey = str(uuid4())
    for stage, elapsed in (("exposure", 0), ("action", 0), ("result", 340), ("return", 800)):
        event = {"id": str(uuid4()), "journey": journey, "platform": "h5", "task": "today", "stage": stage, "elapsed_ms": elapsed}
        for _ in range(2):
            assert client.post(events, json=event).status_code == 204
    assert client.post(events, json={**event, "question": "blocked"}).status_code == 422
    assert client.get(events + "/summary", headers=user).status_code == 403
    report = client.get(events + "/summary", headers=headers).json()["items"][0]
    assert report["completion_rate"] == 1 and report["average_result_ms"] == 340 and report["returns"] == 1


def test_private_event_preserves_profile_snapshot_and_lunar_anchor(client):
    owner, outsider = (session_headers(register_user(client)) for _ in range(2))
    endpoint = f"{API}/me/events"
    profile_data = {"name": "档案原名", "birth": BIRTH}
    profile = client.post(f"{API}/me/profiles", headers=owner, json=profile_data).json()
    event_id = uuid4()
    payload = {
        "title": "私人生日", "note": "合成备注，供核对私人权限", "date": "2020-05-01", "repeat": "每年", "birthday": True,
        "timezone": "America/New_York", "reminder": True, "overflow": "last_day",
        "lunar": {"year": 2020, "month": 4, "day": 1, "leap_month": True},
        "source_profile_id": profile["id"],
    }
    url = f"{endpoint}/{event_id}"
    response = client.put(url, headers=owner, json=payload)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["date"] == "2020-05-23"
    assert saved["source_profile_name"] == "档案原名"
    assert saved["timezone"] == "America/New_York"
    assert saved["note"] == payload["note"]
    assert client.put(url, headers=owner, json=payload).json() == saved
    assert client.get(endpoint, headers=outsider).json() == []
    assert client.put(url, headers=outsider, json=payload).status_code == 404
    assert client.delete(url, headers=outsider).status_code == 204
    assert client.get(endpoint, headers=owner).json() == [saved]
    profile_url = f"{API}/me/profiles/{profile['id']}"
    renamed = client.put(profile_url, headers=owner, json={**profile_data, "name": "档案新名"})
    assert renamed.status_code == 200, renamed.text
    assert client.get(endpoint, headers=owner).json() == [saved]
    assert client.delete(profile_url, headers=owner).status_code == 204
    old_fields = {key: value for key, value in payload.items() if key != "note"}
    edited = client.put(url, headers=owner, json={**old_fields, "reminder": False}).json()
    assert edited["source_profile_name"] == "档案原名" and edited["reminder"] is False
    assert edited["note"] == payload["note"]
    share = client.post(f"{API}/shares", headers=owner, json={"birthday": True})
    assert share.status_code == 201, share.text
    shared_url = f"{API}/shares/{share.json()['id']}"
    assert "私人生日" not in client.get(shared_url).text
    assert payload["note"] not in client.get(shared_url).text
    assert client.delete(url, headers=owner).status_code == 204
    assert client.get(endpoint, headers=owner).json() == []
    assert client.delete(shared_url, headers=owner).status_code == 204
    assert client.get(shared_url).status_code == 404


def test_tarot_question_check_allows_guidance_and_binds_approval_to_the_question_and_owner(client, question_model):
    owner, other = headers_for(client), headers_for(client)
    check = f"{API}/readings/tarot/question-check"
    reveal = f"{API}/readings/tarot/reveal"
    hand = {"spread_id": "single", "draw_id": str(uuid4()), "positions": [4]}
    assert client.post(check, json={"question": "   "}, headers=owner).json() == {"approval": None}
    assert create_reading(client, "tarot", {"topic": "career"}, owner).status_code == 200
    question_model.assert_not_awaited()

    text = "想换个工作，有什么指引？"
    checked = client.post(check, json={"question": text}, headers=owner)
    assert checked.status_code == 200
    approval = checked.json()["approval"]
    vetted = {**hand, "question": text, "question_approval": approval}
    assert client.post(reveal, json=vetted, headers=owner).status_code == 200
    completed = create_reading(client, "tarot", {**vetted, "topic": "career"}, owner)
    assert completed.status_code == 200 and approval not in completed.text
    question_model.assert_awaited_once()

    question_model.return_value.choices[0].message.content = '{"meaningful":false}'
    assert client.post(reveal, json=vetted, headers=other).status_code == 422
    junk = {**vetted, "question": "asdf!!!"}
    assert client.post(check, json={"question": junk["question"]}, headers=owner).status_code == 422
    assert client.post(reveal, json=junk, headers=owner).status_code == 422
    assert create_reading(client, "tarot", junk, owner).status_code == 422
    question_model.return_value.choices[0].message.content = '{}'
    assert client.post(check, json={"question": text}, headers=owner).status_code == 503


def test_tarot_reveals_match_the_saved_spread(client, question_model):
    owner = headers_for(client)
    draw_id = str(uuid4())
    reveal_endpoint = f"{API}/readings/tarot/reveal"
    hand = {"draw_id": draw_id, "spread_id": "timeline"}

    first = client.post(reveal_endpoint, headers=owner, json={**hand, "positions": [77]})
    assert first.status_code == 200
    assert first.json()["position"] == "过去"
    assert (
        client.post(reveal_endpoint, headers=owner, json={**hand, "positions": [77]}).json()
        == first.json()
    )
    second = client.post(reveal_endpoint, headers=owner, json={**hand, "positions": [77, 18]})
    assert second.status_code == 200
    assert second.json()["position"] == "现在"
    assert (
        client.post(
            reveal_endpoint, headers=owner, json={**hand, "positions": [77, 77]}
        ).status_code
        == 422
    )
    assert (
        client.post(reveal_endpoint, headers=owner, json={**hand, "positions": [78]}).status_code
        == 422
    )
    assert client.get(f"{API}/readings", headers=owner).json() == []

    complete = {**hand, "positions": [77, 18, 61], "question": "最近的变化"}
    response = create_reading(client, "tarot", complete, owner, draw_id)
    assert response.status_code == 200
    picked = response.json()["result"]["cards"]
    assert picked[:2] == [first.json(), second.json()]
    assert picked[2]["position"] == "未来"
    assert len({item["index"] for item in picked}) == 3
    assert create_reading(client, "tarot", complete, owner, draw_id).json() == response.json()


def test_tarot_choices_keep_labels_and_common_criterion_in_the_saved_reading(client):
    owner = headers_for(client)
    key = uuid4().hex
    payload = {"spread_id": "choices", "positions": [2, 38, 77], "draw_id": str(uuid4()),
               "choices": ["留在当前团队", "接受新的岗位"], "choice_criterion": "每周可自由安排的时间"}
    response = create_reading(client, "tarot", payload, owner, key)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert saved["result"]["choices"] == payload["choices"]
    assert saved["result"]["choice_criterion"] == payload["choice_criterion"]
    assert all(label in saved["result"]["spread_reading"] for label in payload["choices"])
    assert saved["result"]["action"]
    config = saved["snapshot"]["configuration"]
    assert config["positions"] == payload["positions"]
    assert config["choice_criterion"] == payload["choice_criterion"]
    for index, label in enumerate(payload["choices"], 1):
        assert any(f"第 {index} 牌位" in row["label"] and label in row["label"]
                   for row in saved["snapshot"]["evidence"])
    swapped = {**payload, "choices": list(reversed(payload["choices"]))}
    assert create_reading(client, "tarot", swapped, owner, key).status_code == 409
    assert create_reading(client, "tarot", swapped, owner).json()["result"]["choices"] == swapped["choices"]
    assert client.get(f"{API}/readings/{saved['id']}", headers=owner).json() == saved


def test_liuyao_replays_confirmed_coin_faces_and_keeps_manual_cast_distinct(client):
    owner = session_headers(register_user(client))
    key = uuid4().hex
    coins = [[3, 3, 3], [2, 2, 3], [2, 3, 2], [3, 2, 2], [2, 2, 3], [3, 2, 2]]
    lines = [9, 7, 7, 7, 7, 7]
    payload = {"method": "coins", "coins": coins, "lines": lines}
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, replay = list(pool.map(lambda _: create_reading(client, "liuyao", payload, owner, key), range(2)))
    assert first.status_code == replay.status_code == 200
    reading = first.json()
    assert reading == replay.json()
    assert reading["result"]["coins"] == coins
    assert reading["result"]["hexagram"] == "乾"
    assert reading["result"]["changed_hexagram"] == "姤"
    assert reading["result"]["moving_lines"] == [1]
    assert client.get(f"{API}/readings/{reading['id']}", headers=owner).json() == reading
    assert create_reading(client, "liuyao", {**payload, "lines": [7] * 6}, owner).status_code == 422
    assert create_reading(client, "liuyao", {**payload, "question": "不同输入"}, owner, key).status_code == 409
    manual = create_reading(client, "liuyao", {"method": "manual", "lines": [7] * 6}, owner).json()
    assert manual["result"]["coins"] is None
    assert manual["result"]["changed_hexagram"] is None
    assert manual["result"]["moving_lines"] == []


def test_private_profile_snapshot_and_journal(client):
    owner = headers_for(client, email=f"{uuid4().hex}@example.com")
    other = headers_for(client, email=f"{uuid4().hex}@example.com")
    profile = client.post(
        f"{API}/me/profiles", headers=owner, json={"name": "本人", "birth": BIRTH}
    )
    assert profile.status_code == 201
    profile_id = profile.json()["id"]
    key = uuid4().hex
    assert create_reading(client, "bazi", {"profile_id": profile_id}, other).status_code == 404
    reading = create_reading(client, "bazi", {"profile_id": profile_id}, owner, key).json()
    assert client.delete(f"{API}/me/profiles/{profile_id}", headers=owner).status_code == 204
    assert create_reading(client, "bazi", {"profile_id": profile_id}, owner, key).json() == reading
    payload = {"title": "今日", "body": "记录", "reading_id": reading["id"]}
    target = f"{API}/me/journal/2026-11-26"
    assert client.put(target, headers=other, json=payload).status_code == 404
    assert client.put(target, headers=owner, json=payload).status_code == 200
    assert client.get(f"{API}/me/journal", headers=other).json() == []


def test_journal_search_and_deleted_source_are_private(client):
    owner = session_headers(register_user(client))
    other = session_headers(register_user(client))
    reading = create_reading(client, "tarot", {"positions": [4]}, owner).json()
    journal = f"{API}/me/journal"
    target = f"{journal}/2026-11-26"
    payload = {"title": "今日", "body": "含有 50% 的私人日记", "reading_id": reading["id"]}
    assert client.put(target, headers=owner, json=payload).json()["source_was_linked"]
    assert client.get(target, headers=other).status_code == 404
    assert client.get(journal, headers=other, params={"q": "私人日记"}).json() == []
    match = client.get(journal, headers=owner, params={"q": "50%"}).json()
    assert len(match) == 1 and match[0]["reading_id"] == reading["id"]
    assert client.get(journal, headers=owner, params={"q": "2026-11-26"}).json() == match
    assert client.get(journal, headers=owner, params={"q": "50%", "before": "2026-11-26"}).json() == []

    assert client.delete(f"{API}/readings/{reading['id']}", headers=owner).status_code == 204
    original = client.get(target, headers=owner).json()
    assert original["source_was_linked"] and original["reading_id"] is None
    edit = {"title": "今天", "body": "编辑后的正文"}
    assert client.put(target, headers=owner, json=edit).json()["source_was_linked"]
    assert not client.put(target, headers=owner, json={**edit, "detach_source": True}).json()["source_was_linked"]
    assert client.delete(target, headers=owner).status_code == 204
    assert client.get(target, headers=owner).status_code == 404


def test_report_share_preview_and_birthday_summary(client):
    owner = session_headers(register_user(client))
    other = session_headers(register_user(client))
    reading = create_reading(client, "bazi", {"birth": BIRTH}, owner).json()
    report = client.post(
        f"{API}/reports",
        json={"template": "bazi", "reading_id": reading["id"]},
        headers={**owner, "Idempotency-Key": uuid4().hex},
    )
    assert report.status_code == 200, report.text
    share = f"{API}/shares"
    source = {"report_id": report.json()["id"]}
    preview = client.post(f"{share}/preview", headers=owner, json=source)
    assert preview.status_code == 200, preview.text
    assert preview.json()["title"] == "四柱与五行报告"
    assert client.post(f"{share}/preview", headers=other, json=source).status_code == 404
    assert client.post(share, headers=other, json=source).status_code == 404
    assert client.post(share, headers=owner, json={**source, "birthday": True}).status_code == 422
    published = client.post(share, headers=owner, json=source)
    assert published.status_code == 201, published.text
    record = published.json()
    assert {key: record[key] for key in preview.json()} == preview.json()
    public = client.get(f"{share}/{record['id']}", headers=other)
    assert public.json() == record
    assert all(fragment not in public.text for fragment in ("年柱", "2022-08-28", BIRTH["birth_time"]))
    assert set(record) == {"title", "summary", "id", "created_at", "expires_at"}
    assert client.get(share, headers=other).json() == []

    birthday = client.post(share, headers=owner, json={"birthday": True, "include_summary": False})
    assert birthday.status_code == 201, birthday.text
    assert birthday.json()["title"] == "生日祝福" and birthday.json()["summary"] == ""
    assert {item["id"] for item in client.get(share, headers=owner).json()} == {record["id"], birthday.json()["id"]}
    assert client.delete(f"{API}/readings/{reading['id']}", headers=owner).status_code == 204
    assert client.get(f"{share}/{record['id']}").status_code == 404
    birthday_url = f"{share}/{birthday.json()['id']}"
    assert client.delete(birthday_url, headers=owner).status_code == 204
    assert client.get(birthday_url).status_code == 404


def test_oracle_filters_by_topic_replays_and_falls_back(client, monkeypatch):
    from app.readings import oracle

    actor = headers_for(client)
    for topic in oracle.TOPICS:
        payload = {"topic": topic, "question": "私人问题"}
        key = uuid4().hex
        first = create_reading(client, "oracle", payload, actor, key)
        assert first.status_code == 200, first.text
        item = first.json()
        result = item["result"]
        assert result["requested_topic"] == result["drawn_from"] == topic
        assert topic in result["topics"] and not result["fallback"]
        assert result["reflection"] and result["library_version"] == item["rules_version"]
        assert create_reading(client, "oracle", payload, actor, key).json() == item
        assert create_reading(client, "oracle", payload, actor).json()["id"] != item["id"]
    monkeypatch.setattr(oracle, "ENTRIES", tuple(item for item in oracle.ENTRIES if "study" not in item["topics"]))
    fallback = create_reading(client, "oracle", {"topic": "study"}, actor).json()["result"]
    assert fallback["fallback"] and fallback["drawn_from"] == "general"
    assert fallback["requested_topic"] == "study" and "general" in fallback["topics"]


def test_feedback_status_and_opt_in_platform(client):
    owner = session_headers(register_user(client))
    other = session_headers(register_user(client))
    route = f"{API}/me/feedback"
    payload = {"category": "内容纠错", "body": "  测试条目  ", "status": "resolved"}
    assert client.post(route, headers=headers_for(client), json=payload).status_code == 403
    created = client.post(route, headers=owner, json=payload)
    assert created.status_code == 201, created.text
    assert created.json()["body"] == "测试条目" and created.json()["status"] == "received"
    assert created.json()["platform"] is None
    attached = client.post(route, headers=owner, json={**payload, "platform": "mp-weixin"})
    assert attached.status_code == 201 and attached.json()["platform"] == "mp-weixin"
    assert client.get(route, headers=owner).json() == [attached.json(), created.json()]
    assert client.get(route, headers=other).json() == []


def test_birth_profiles_keep_one_default_and_protect_other_accounts(client):
    owner = session_headers(register_user(client))
    other = session_headers(register_user(client))
    route = f"{API}/me/profiles"

    def add(name):
        result = client.post(route, headers=owner, json={"name": name, "birth": BIRTH})
        assert result.status_code == 201, result.text
        return result.json()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(add, ("档案甲", "档案乙")))
    assert sum(item["is_default"] for item in (first, second)) == 1
    previous, selected = sorted((first, second), key=lambda item: not item["is_default"])
    change = f"{route}/{selected['id']}/default"
    assert client.put(change, headers=other).status_code == 404
    assert client.put(change, headers=owner).json()["is_default"]
    listing = client.get(route, headers=owner).json()
    assert [(item["id"], item["is_default"]) for item in listing] == [
        (selected["id"], True),
        (previous["id"], False),
    ]
    assert client.delete(f"{route}/{selected['id']}", headers=owner).status_code == 204
    assert client.get(route, headers=owner).json()[0]["is_default"]


def test_bazi_pair_reads_two_owned_profiles_and_reports_saved_snapshot(client):
    owner = session_headers(register_user(client))
    other = session_headers(register_user(client))
    route = f"{API}/me/profiles"

    def add(name, headers, birth):
        return client.post(route, headers=headers, json={"name": name, "birth": birth}).json()["id"]

    first = add("私人甲", owner, BIRTH)
    second = add("私人乙", owner, {"year": 2024, "month": 2, "day": 4})
    foreign = add("外部档案", other, BIRTH)
    payload = {"first_id": first, "second_id": second}
    assert (
        create_reading(client, "match-bazi", {**payload, "second_id": first}, owner).status_code
        == 422
    )
    assert (
        create_reading(client, "match-bazi", {**payload, "second_id": foreign}, owner).status_code
        == 404
    )
    key = uuid4().hex
    response = create_reading(client, "match-bazi", payload, owner, key)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["result"]["first"]["chart"]["pillars"]["day"]["ganzhi"] == "癸丑"
    assert result["result"]["second"]["chart"]["pillars"]["hour"] is None
    assert client.delete(f"{route}/{second}", headers=owner).status_code == 204
    assert create_reading(client, "match-bazi", payload, owner, key).json() == result
    reading_id = result["id"]
    report = client.post(
        f"{API}/reports",
        headers={**owner, "Idempotency-Key": uuid4().hex},
        json={"template": "match-bazi", "reading_id": reading_id},
    )
    assert report.status_code == 200, report.text
    assert [part["title"] for part in report.json()["sections"] if part["title"] in ("甲方命盘", "乙方命盘")] == ["甲方命盘", "乙方命盘"]
    share = client.post(f"{API}/shares", headers=owner, json={"reading_id": reading_id})
    assert share.status_code == 201
    assert "私人" not in client.get(f"{API}/shares/{share.json()['id']}").text


def test_bazi_solar_clock_replay_saved_result_and_input_validation(client):
    owner = session_headers(register_user(client))
    data = {"birth": {**BIRTH, "birth_time": "00:20"}, "longitude": 104.0665, "city": "成都"}
    key = uuid4().hex
    response = create_reading(client, "bazi", data, owner, key)
    assert response.status_code == 200, response.text
    reading = response.json()
    assert reading["result"]["clock_basis"] == "apparent_solar"
    assert reading["result"]["birth_city"] == "成都"
    assert not reading["saved"]
    assert create_reading(client, "bazi", data, owner, key).json() == reading
    assert create_reading(client, "bazi", {**data, "longitude": 120}, owner, key).status_code == 409
    assert create_reading(client, "bazi", {**data, "longitude": 181}, owner).status_code == 422
    path = f"{API}/readings/{reading['id']}"
    assert client.put(path, headers=owner, json={"saved": True}).json()["saved"]
    saved = client.get(path, headers=owner).json()
    assert saved["saved"] and saved["result"] == reading["result"]


def test_bazi_api_preserves_lunar_snapshot_and_accepts_minute_precision(client):
    owner = session_headers(register_user(client))
    lunar = {"calendar": "lunar", "year": 2020, "month": 4, "day": 1, "leap_month": True}
    profile = client.post(
        f"{API}/me/profiles", headers=owner, json={"name": "农历档案", "birth": lunar}
    )
    assert profile.status_code == 201
    result = create_reading(client, "bazi", {"profile_id": profile.json()["id"]}, owner).json()
    assert result["result"]["solar_date"] == "2020-05-23"
    assert result["result"]["birth_snapshot"]["leap_month"]
    birth = {"year": 2024, "month": 2, "day": 4, "birth_time": "16:27"}
    response = create_reading(client, "bazi", {"birth": birth, "minute_precision": True}, owner)
    assert response.status_code == 200, response.text
    assert response.json()["result"]["candidates"]["year"] == ["癸卯", "甲辰"]
    conflicting = create_reading(
        client, "bazi", {"birth": birth, "late_zi": True, "split_zi": True}, owner
    )
    assert conflicting.status_code == 422


def test_profiles_keep_beijing_default_and_birth_precision_across_charts(client):
    owner = session_headers(register_user(client))
    route = f"{API}/me/profiles"
    birth = {"year": 2024, "month": 2, "day": 4, "birth_time": "16:27:00"}
    ids = {}
    for precision in ("minute", "second"):
        profile = client.post(
            route,
            headers=owner,
            json={
                "name": precision,
                "birth": birth,
                "details": {"time_precision": precision},
            },
        )
        assert profile.status_code == 201, profile.text
        saved = profile.json()
        assert saved["birth"]["timezone"] == "Etc/GMT-8"
        assert saved["details"]["time_precision"] == precision
        ids[precision] = saved["id"]
        chart = create_reading(client, "bazi", {"profile_id": saved["id"]}, owner).json()["result"]
        assert chart["time_precision"] == precision
    pair = create_reading(
        client,
        "match-bazi",
        {
            "first_id": ids["minute"],
            "second_id": ids["second"],
        },
        owner,
    ).json()["result"]
    assert pair["first"]["chart"]["candidates"]["year"] == ["癸卯", "甲辰"]
    assert pair["second"]["chart"]["candidates"] == {}
    assert pair["second"]["chart"]["time_precision"] == "second"


def test_agent_first_conversation_key_is_atomic_and_scoped_to_owner(client):
    owner = headers_for(client, email=f"{uuid4().hex}@example.com")
    other = headers_for(client, email=f"{uuid4().hex}@example.com")
    endpoint = f"{API}/ai/conversations"
    key = {"Idempotency-Key": str(uuid4())}
    payload = {"role": "tarot"}

    def create(headers):
        response = client.post(endpoint, json=payload, headers={**headers, **key})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(create, [owner, owner])
    assert first == second
    assert create(other) != first
    assert client.get(f"{endpoint}/{first}", headers=other).status_code == 404
    assert client.get(f"{endpoint}/{first}/turns", headers=owner).json() == []
    assert [item["id"] for item in client.get(endpoint, headers=owner).json()] == [first]


@pytest.mark.parametrize(("role", "name", "question"), [
    ("tarot", "拾光", "怎么把问题问具体？"),
    ("astrologer", "观澜", "本命和行运怎么区分？"),
    ("diviner", "问舟", "怎么比较两个选项？"),
    ("dream", "夜语", "我梦见雨中赶路，可以怎么整理醒后的感受？"),
    ("report", "知微", "怎么看报告的依据和版本？"),
])
def test_official_role_first_general_turn_without_a_reading(client, role, name, question):
    owner = headers_for(client, email=f"{uuid4().hex}@example.com")
    client.app.state.agent = build_agent(AsyncOpenAI(api_key="unit-testing"), "test-model")
    roles = client.get(f"{API}/ai/roles").json()
    advertised = next(item for item in roles if item["id"] == role)
    assert advertised["name"] == name and advertised["opening"].endswith("？")

    def model(messages, info):
        assert any(name in (getattr(message, "instructions", None) or "") for message in messages)
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"text": "已收到你的问题。", "source_ids": []})])

    endpoint = f"{API}/ai/conversations"
    key = str(uuid4())
    created = client.post(endpoint, json={"role": role}, headers={**owner, "Idempotency-Key": key})
    assert created.status_code == 201, created.text
    conversation = created.json()
    assert conversation["title"] == name and conversation["reading_id"] is None
    with client.app.state.agent.override(model=FunctionModel(model)):
        turns = f"{endpoint}/{conversation['id']}/turns"
        response = client.post(turns, json={"client_message_id": key, "text": question, "task": "general"}, headers=owner)
        completed = event_payloads(response)[-1]
        assert completed["status"] == "complete", completed
        assert completed["reply"]["text"] == "已收到你的问题。"


def test_agent_history_role_scope_and_request_bound_execution(client):
    owner = headers_for(client, email=f"{uuid4().hex}@example.com")
    other = headers_for(client, email=f"{uuid4().hex}@example.com")
    reading_id = create_reading(client, "tarot", {}, owner).json()["id"]
    anchor = f"{API}/ai/conversations"
    payload = {"role": "tarot", "reading_id": reading_id}
    assert (
        client.post(anchor, json={**payload, "role": "diviner"}, headers=owner).status_code == 422
    )
    assert client.post(anchor, json=payload, headers=other).status_code == 404
    first = client.post(anchor, json=payload, headers=owner).json()["id"]
    second = client.post(anchor, json=payload, headers=owner).json()["id"]
    assert first != second
    first_turns = f"{anchor}/{first}/turns"
    second_turns = f"{anchor}/{second}/turns"
    send = {"client_message_id": str(uuid4()), "text": "这张牌的牌位如何解读？", "task": "reading"}
    assert client.post(first_turns, json=send, headers=owner).status_code == 503

    unsupported = client.post(anchor, json={"role": "tarot"}, headers=owner).json()["id"]
    ask = client.post(f"{anchor}/{unsupported}/turns", json=send, headers=owner)
    assert event_payloads(ask)[0]["reply"]["needs_input"] is True

    invoked = []
    client.app.state.agent = build_agent(AsyncOpenAI(api_key="unit-testing"), "test-model")

    def model(messages, info):
        invoked.append(1)
        snapshot = next(
            (
                part.content
                for msg in messages
                for part in msg.parts
                if isinstance(part, ToolReturnPart) and part.tool_name == "read_snapshot"
            ),
            None,
        )
        if snapshot is None:
            return ModelResponse(
                parts=[
                    ToolCallPart("read_snapshot", {}),
                    ToolCallPart("read_reference", {"source_id": "tarot-positions"}),
                ]
            )
        assert snapshot["source_id"] == reading_id
        assert any(
            isinstance(part, ToolReturnPart)
            and part.tool_name == "read_reference"
            and part.content.get("source_id") == "tarot-positions"
            for message in messages
            for part in message.parts
        )
        return ModelResponse(
            parts=[
                ToolCallPart(
                    info.output_tools[0].name,
                    {
                        "text": "根据这次牌面，先明确你最关心的问题。",
                        "source_ids": [reading_id, "tarot-positions"],
                    },
                )
            ]
        )

    with client.app.state.agent.override(model=FunctionModel(model)):
        assert client.get(first_turns, headers=owner).json() == []
        assert invoked == []
        response = client.post(first_turns, json=send, headers=owner)
        started, completed = event_payloads(response)
        assert started["status"] == "running"
        assert completed["status"] == "complete", completed
        assert completed["reply"]["citations"][0]["id"] == reading_id
        assert completed["reply"]["citations"][1]["id"] == "tarot-positions"
        assert client.get(first_turns, headers=owner).json() == [completed]
        assert client.get(first_turns, headers=other).status_code == 404
        assert client.get(second_turns, headers=owner).json() == []
        assert event_payloads(client.post(first_turns, json=send, headers=owner)) == [completed]
        assert len(invoked) == 2


def test_account_details_notes_and_revocable_share(client, question_model):
    owner = headers_for(client, email=f"{uuid4().hex}@example.com")
    other = headers_for(client, email=f"{uuid4().hex}@example.com")
    assert (
        client.put(
            f"{API}/me",
            headers=owner,
            json={"display_name": "新昵称", "details": {"bio": "个人介绍"}},
        ).json()["details"]["bio"]
        == "个人介绍"
    )
    item = create_reading(
        client,
        "tarot",
        {
            "question": "此处是私人问题",
            "positions": [4],
        },
        owner,
    ).json()
    assert (
        create_reading(
            client,
            "tarot",
            {
                "spread_id": "timeline",
                "positions": [2, 2, 2],
            },
            owner,
        ).status_code
        == 422
    )
    path = f"{API}/readings/{item['id']}"
    assert (
        client.put(path, headers=owner, json={"note": "私人笔记", "saved": True}).json()["note"]
        == "私人笔记"
    )
    assert client.put(path, headers=other, json={"note": "修改"}).status_code == 404
    share = client.post(f"{API}/shares", json={"reading_id": item["id"]}, headers=owner)
    assert share.status_code == 201, share.text
    url = f"{API}/shares/{share.json()['id']}"
    public = client.get(url)
    assert public.status_code == 200
    assert item["result"]["cards"][0]["name"] in public.text
    assert "此处是私人问题" not in public.text and "私人笔记" not in public.text
    assert client.delete(url, headers=other).status_code == 204
    assert client.get(url).status_code == 200
    assert client.delete(url, headers=owner).status_code == 204
    assert client.get(url).status_code == 404


def test_ziwei_period_is_owned_and_uses_preserved_birth_data(client):
    owner, other = (session_headers(register_user(client)) for _ in range(2))
    birth = {"year": 1984, "month": 2, "day": 2, "birth_time": "00:30"}
    profile = client.post(f"{API}/me/profiles", headers=owner, json={"name": "紫微样盘档案", "birth": birth, "details": {"gender": "男"}})
    assert profile.status_code == 201, profile.text
    profile_id = profile.json()["id"]
    path = {"profile_id": profile_id}
    assert create_reading(client, "ziwei", path, other).status_code == 404
    key = uuid4().hex
    created = create_reading(client, "ziwei", path, owner, key)
    assert created.status_code == 200, created.text
    item = created.json()
    assert create_reading(client, "ziwei", path, owner, key).json() == item
    assert item["snapshot"]["configuration"]["profile_id"] == profile_id
    assert item["result"]["profile_name"] == "紫微样盘档案"
    evidence = item["snapshot"]["evidence"]
    assert sum(row["path"].startswith("/palaces/") and row["path"].endswith("/branch") for row in evidence) == 12
    assert item["result"]["input"]["time_precision"] == "minute"
    period_path = f"{API}/readings/ziwei/{item['id']}/periods"
    assert client.get(period_path, headers=other, params={"year": 2026}).status_code == 404
    before = client.get(period_path, headers=owner, params={"day": "2026-02-16"}).json()
    after = client.get(period_path, headers=owner, params={"year": 2026}).json()
    assert before["year"] == 2025 and before["yearly"]["branch"] == "巳"
    assert after["year"] == 2026 and after["yearly"]["branch"] == "午"
    assert after["nominal_age"] == 43 and after["decadal"]["age_range"] == [36, 45]
    assert client.get(period_path, headers=owner, params={"year": 1983}).status_code == 422
    assert client.delete(f"{API}/me/profiles/{profile_id}", headers=owner).status_code == 204
    assert client.get(period_path, headers=owner, params={"year": 2026}).json() == after
    assert client.get(f"{API}/readings/{item['id']}", headers=owner).json() == item


@pytest.mark.parametrize("details", [{"gender": "女"}, {"gender": "女", "approximate_time": "23:20"}])
def test_ziwei_requires_a_recorded_birth_clock(client, details):
    owner = session_headers(register_user(client))
    data = {"name": "紫微缺时样本", "birth": {"year": 2023, "month": 3, "day": 22}, "details": details}
    profile = client.post(f"{API}/me/profiles", headers=owner, json=data)
    assert profile.status_code == 201, profile.text
    response = create_reading(client, "ziwei", {"profile_id": profile.json()["id"]}, owner)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "ziwei_birth_hour_required"


def test_advanced_chart_reuses_frozen_pair_after_deletion_and_method_change(client):
    owner = session_headers(register_user(client))
    other = session_headers(register_user(client))

    def member(name, time):
        data = {"name": name, "birth": {**BIRTH, "birth_time": time}}
        profile = client.post(f"{API}/me/profiles", headers=owner, json=data).json()
        return {"profile_id": profile["id"], "latitude": 31.23, "longitude": 121.47}

    first = member("历史甲", "01:50")
    second = member("历史乙", "09:40")
    pair = create_reading(client, "match-astro", {"first": first, "second": second}, owner).json()
    assert client.delete(f"{API}/me/profiles/{first['profile_id']}", headers=owner).status_code == 204
    request = {"source_reading_id": pair["id"], "method": "composite",
               "first": {"profile_id": first["profile_id"]}, "second": {"profile_id": second["profile_id"]}}
    response = create_reading(client, "advanced-astro", request, owner)
    assert response.status_code == 200, response.text
    combined = response.json()["result"]
    assert combined["settings"]["source_reading_id"] == pair["id"]
    assert combined["members"][0]["birth"]["birth_time"] == "01:50:00"
    assert combined["members"][1]["name"] == "历史乙"
    next_request = {key: value for key, value in request.items() if key != "second"}
    changed = create_reading(client, "advanced-astro", {**next_request, "method": "secondary", "target_date": "2027-01-01"}, owner)
    assert changed.status_code == 200, changed.text
    assert changed.json()["result"]["members"] == combined["members"][:1]
    assert create_reading(client, "advanced-astro", request, other).status_code == 404
    swapped = create_reading(client, "advanced-astro", {**request, "first": request["second"], "second": request["first"]}, owner).json()
    assert swapped["result"]["chart"] == combined["chart"]


def test_transit_recomputes_from_its_embedded_natal(client):
    owner = session_headers(register_user(client))
    other = session_headers(register_user(client))
    instant = "2026-12-31T18:30:00Z"
    original = create_reading(client, "astro-transit", {"sample_natal": True, "instant": instant, "timezone": "Asia/Shanghai"}, owner)
    assert original.status_code == 200, original.text
    result = original.json()
    request = {"source_transit_id": result["id"], "instant": instant, "timezone": "America/New_York"}
    recalculated = client.post(f"{API}/readings/astro-transit/preview", headers=owner, json=request)
    assert recalculated.status_code == 200, recalculated.text
    assert recalculated.json()["natal"] == result["result"]["natal"]
    assert recalculated.json()["utc"] == result["result"]["utc"]
    assert recalculated.json()["moving"] == result["result"]["moving"]
    assert recalculated.json()["local"].startswith("2026-12-31T13:30")
    assert client.post(f"{API}/readings/astro-transit/preview", headers=other, json=request).status_code == 404


def test_transit_is_pinned_to_owned_natal_snapshot_and_same_instant(client):
    owner, other = (session_headers(register_user(client)) for _ in range(2))
    birth = {"year": 2000, "month": 1, "day": 1, "birth_time": "12:00", "timezone": "Europe/London"}
    options = {"birth": birth, "longitude": -.1278, "latitude": 51.5074}
    response = create_reading(client, "astro", options, owner)
    assert response.status_code == 200, response.text
    natal = response.json()
    preview = f"{API}/readings/astro-transit/preview"
    reference = {"natal_id": natal["id"], "instant": "2000-01-01T12:00:00Z", "timezone": "Europe/London", "days": 1}
    assert client.post(preview, headers=other, json=reference).status_code == 404
    response = client.post(preview, headers=owner, json=reference)
    assert response.status_code == 200, response.text
    observed = response.json()
    changed_zone = client.post(preview, headers=owner, json={**reference, "timezone": "Asia/Shanghai"}).json()
    assert changed_zone["active"] == observed["active"] and changed_zone["utc"] == observed["utc"]
    assert changed_zone["local"] != observed["local"]
    assert any(item["first"] == item["second"] == "sun" and item["phase"] == "exact" for item in observed["active"])
    assert observed["natal_version"] == natal["rules_version"] and observed["upcoming"]
    upcoming = next(item for item in observed["upcoming"] if item["exact_at"] > reference["instant"].replace("Z", "+00:00"))
    check = client.post(preview, headers=owner, json={**reference, "instant": upcoming["exact_at"], "days": 0}).json()
    link = next(item for item in check["active"] if (item["first"], item["second"], item["angle"]) == (upcoming["first"], upcoming["second"], upcoming["angle"]))
    assert link["phase"] == "exact" and link["orb"] < .00003

    key = uuid4().hex
    saved = create_reading(client, "astro-transit", reference, owner, key)
    assert saved.status_code == 200, saved.text
    assert saved.json()["result"] == observed
    assert create_reading(client, "astro-transit", reference, owner, key).json() == saved.json()
    assert client.delete(f"{API}/readings/{natal['id']}", headers=owner).status_code == 204
    archive = client.get(f"{API}/readings/{saved.json()['id']}", headers=owner).json()
    assert archive["result"]["natal"] == natal["result"]
    date_chart = create_reading(client, "astro", {"birth": {**birth, "birth_time": None}}, owner).json()
    assert client.post(preview, headers=owner, json={**reference, "natal_id": date_chart["id"]}).status_code == 422
    report = client.post(f"{API}/reports", headers={**owner, "Idempotency-Key": uuid4().hex},
                         json={"reading_id": date_chart["id"], "template": "astro"})
    assert report.status_code == 200, report.text


def test_real_natal_is_saved_and_can_be_bound_to_astrologer(client):
    owner = headers_for(client, email=f"{uuid4().hex}@example.com")
    reading = create_reading(
        client,
        "astro",
        {
            "birth": BIRTH,
            "latitude": 30.2741,
            "longitude": 120.1551,
            "house_system": "placidus",
        },
        owner,
    )
    assert reading.status_code == 200, reading.text
    assert len(reading.json()["result"]["cusps"]) == 12
    reading_id = reading.json()["id"]
    conversations = f"{API}/ai/conversations"
    created = client.post(
        conversations, json={"role": "astrologer", "reading_id": reading_id}, headers=owner
    )
    assert created.status_code == 201, created.text
    path = f"{conversations}/{created.json()['id']}"
    renamed = client.put(path, headers=owner, json={"title": "本命盘解读"})
    assert renamed.json()["reading_id"] == reading_id
    assert client.get(path, headers=owner).json()["title"] == "本命盘解读"
    assert client.put(path, headers=owner, json={"reading_id": None}).json()["reading_id"] is None


def test_login_hands_off_one_owned_guest_reading(client):
    email = f"{uuid4().hex}@example.com"
    other = headers_for(client, email=email)
    guest = headers_for(client)
    inherited = create_reading(client, "tarot", {}, guest).json()["id"]
    untouched = create_reading(client, "oracle", {}, guest).json()["id"]
    path = f"{API}/readings/{inherited}"
    denied = client.post(
        f"{API}/auth/login",
        headers=guest,
        json={
            "email": email,
            "password": "wrong-password",
            "transport": "bearer",
            "carry_reading_id": inherited,
        },
    )
    assert denied.status_code == 401
    assert client.get(path, headers=guest).status_code == 200
    result = client.post(
        f"{API}/auth/login",
        headers=guest,
        json={
            "email": email,
            "password": PASSWORD,
            "transport": "bearer",
            "carry_reading_id": inherited,
        },
    )
    assert result.status_code == 200 and result.json()["handoff_reading_id"] == inherited
    assert client.get(path, headers=other).status_code == 200
    assert client.get(path, headers=guest).status_code == 404
    assert client.get(f"{API}/readings/{untouched}", headers=guest).status_code == 200


def test_light_readings_and_dream_privacy(client):
    owner = headers_for(client, email=f"{uuid4().hex}@example.com")
    other = headers_for(client)
    dice = create_reading(client, "dice", {}, owner).json()
    assert 1 <= dice["result"]["house"] <= 12
    answer = create_reading(client, "book", {}, owner).json()["result"]["answer"]
    second = create_reading(client, "book", {"previous_answer": answer}, owner)
    assert second.json()["result"]["answer"] != answer
    dream = create_reading(client, "dream", {"text": "私密梦境测试", "mood": "好奇"}, owner).json()
    assert dream["result"]["mood"] == "好奇"
    assert client.get(f"{API}/readings/{dream['id']}", headers=other).status_code == 404
    share = client.post(f"{API}/shares", json={"reading_id": dream["id"]}, headers=owner).json()
    assert "私密梦境测试" not in client.get(f"{API}/shares/{share['id']}").text


def test_report_is_bound_to_actual_bazi_and_keeps_snapshot(client):
    owner = headers_for(client, email=f"{uuid4().hex}@example.com")
    other = headers_for(client, email=f"{uuid4().hex}@example.com")
    reading = create_reading(client, "bazi", {"birth": BIRTH}, owner).json()
    source = {"template": "bazi", "reading_id": reading["id"]}
    options = {**owner, "Idempotency-Key": uuid4().hex}
    first = client.post(f"{API}/reports", json=source, headers=options)
    assert first.status_code == 200, first.text
    report = first.json()
    assert "年柱：壬寅" in report["sections"][1]["content"]
    assert "时柱：癸丑" in report["sections"][1]["content"]
    assert client.post(f"{API}/reports", json=source, headers=options).json() == report
    path = f"{API}/reports/{report['id']}"
    assert client.get(path, headers=other).status_code == 404
    assert client.delete(f"{API}/readings/{reading['id']}", headers=owner).status_code == 204
    snapshot = client.get(path, headers=owner).json()
    assert snapshot["reading_id"] is None
    assert snapshot["sections"] == report["sections"]


def test_bazi_study_documents_handover_perspectives_and_group_evidence(client):
    def sample(members, **opts):
        reply = client.post(f"{API}/bazi/example", json={"members": members, **opts})
        assert reply.status_code == 200, reply.text
        return reply.json()

    ids = ["sample-a", "sample-b", "sample-c"]
    natal = sample(ids[:1])
    chart = natal["members"][0]["chart"]
    assert [chart["pillars"][k]["ganzhi"] for k in ("year", "month", "day", "hour")] == [
        "庚午",
        "壬午",
        "辛亥",
        "癸巳",
    ]
    annual = sample(ids[:1], chapter="annual", year=2027)
    early, late = annual["segments"]
    assert annual["annual"] == "丁未"
    assert early["stage"] == "乙酉大运" and late["stage"] == "丙戌大运"
    assert early["end"] == late["start"] == "2027-11-22 21:30:00"
    assert early["start"].startswith("2027-02-04") and late["end"].startswith("2028-02-04")
    decade = sample(ids[:1], chapter="decade", cycle=late["start"])
    assert decade["period"]["ganzhi"] == "丙戌"
    assert "next_period" in decade
    if decade["next_period"] and decade["current_period"]:
        assert decade["next_period"]["start"] == decade["current_period"]["end"]
    assert "active_segment_start" in annual
    assert {item["id"].split("-", 1)[1] for item in early["cards"]} >= {"overview", "career", "money", "love", "health"}
    assert sample(ids[:1], chapter="annual", year=1990)["segments"][0]["stage"] == "未起运"
    group = sample(ids, chapter="relations", scene="家人")
    assert [p["ids"] for p in group["pairs"]] == [ids[:2], ids[::2], ids[1:]]
    for theme in group["groups"]:
        assert len(theme["pairs"]) == len(theme["insight"]["evidence"]) >= 2
        assert len({tuple(pair) for pair in theme["pairs"]}) == len(theme["pairs"])
    pair = sample(ids[:2], chapter="relations")
    assert "食神" in pair["cards"][1]["text"] and "偏印" in pair["cards"][2]["text"]
    reverse = sample(ids[1::-1], chapter="relations")
    assert reverse["cards"][1]["evidence"] == pair["cards"][2]["evidence"]
    cards = [
        *natal["cards"],
        *early["cards"],
        *late["cards"],
        *decade["cards"],
        *pair["cards"],
        *(t["insight"] for t in group["groups"]),
    ]
    for insight in cards:
        assert insight["text"] and insight["advice"] and insight["evidence"]
        assert all(e["rule"] and e["value"] and e["source"] for e in insight["evidence"])
        assert all(
            ref["member"] in ids and ref["pillar"] in chart["pillars"]
            for e in insight["evidence"]
            for ref in e["refs"]
        )


def test_bazi_study_ownership_missing_time_and_historical_member_drilldown(client):
    owner, outsider = (session_headers(register_user(client)) for _ in range(2))
    profiles, endpoint = f"{API}/me/profiles", f"{API}/readings/bazi-study"
    ids = []
    for name, birth in [
        ("甲", BIRTH),
        ("乙", {"year": 1992, "month": 3, "day": 8, "birth_time": "14:20"}),
        ("丙", {"year": 2024, "month": 2, "day": 4}),
    ]:
        reply = client.post(
            profiles,
            headers=owner,
            json={"name": name, "birth": birth, "details": {"gender": "女"}},
        )
        assert reply.status_code == 201, reply.text
        ids.append(reply.json()["id"])

    def read(members, **options):
        return client.post(endpoint, headers=owner, json={"members": members, **options})

    group = read(ids, chapter="relations").json()
    assert read(ids, chapter="relations").json()["id"] == group["id"]
    assert [p["partial"] for p in group["result"]["pairs"]] == [False, True, True]
    assert group["rules_version"] == group["result"]["version"] == "ziping-study-relations-2"
    charts = {item["id"]: item["chart"] for item in group["result"]["members"]}
    for pair in group["result"]["pairs"]:
        assert [item["id"] for item in pair["overview"]] == ["shared", "communication", "ask"]
        directions = ["from-" + member_id for member_id in pair["ids"]] if all(
            charts[member_id]["day_master"] for member_id in pair["ids"]
        ) else []
        assert [card["id"] for card in pair["cards"] if card["id"].startswith("from-")] == directions
        for idea in pair["overview"]:
            assert idea["advice"] and idea["evidence"]
            for fact in idea["evidence"]:
                assert fact["source"]
                assert all(ref["member"] in pair["ids"] for ref in fact["refs"])
                assert all(ref["pillar"] != "hour" for ref in fact["refs"] if ref["member"] == ids[2])
    reply = client.post(profiles, headers=owner, json={
        "name": "未知生时样本", "birth": {"year": 1995, "month": 6, "day": 8}, "details": {"gender": "女"},
    })
    partial_id = reply.json()["id"]
    partial = read([partial_id], chapter="annual", year=2026).json()["result"]
    assert partial["members"][0]["chart"]["day_master"]
    assert partial["members"][0]["chart"]["pillars"]["hour"] is None
    segment = partial["segments"][0]
    assert segment["stage"] == "起运资料待补"
    assert [item["id"] for item in segment["cards"]] == ["0-overview", "0-career", "0-money", "0-love"]
    assert all(ref["pillar"] != "hour" for card in segment["cards"] for fact in card["evidence"] for ref in fact["refs"])
    history = client.get(f"{API}/readings/summaries", headers=owner,
                         params={"kind": "bazi-study", "study_chapter": "relations"}).json()["items"]
    assert any(item["id"] == group["id"] for item in history)
    assert all(item["study_chapter"] == "relations" for item in history)
    assert read([ids[0], ids[0]], chapter="relations").status_code == 422
    assert read([str(uuid4()) for _ in range(7)], chapter="relations").status_code == 422

    report = client.post(
        f"{API}/reports",
        headers={**owner, "Idempotency-Key": uuid4().hex},
        json={"template": "match-bazi", "reading_id": group["id"]},
    )
    assert report.status_code == 200, report.text
    links = [p["insight_id"] for p in report.json()["sections"]]
    assert all("pair:" + ",".join(p["ids"]) in links for p in group["result"]["pairs"])

    missing = group["result"]["members"][2]["chart"]
    assert missing["pillars"]["hour"] is None and len(missing["candidate_periods"]) == 2
    assert missing["candidate_periods"][0]["end"] == missing["candidate_periods"][1]["start"]
    assert read([ids[2]], chapter="decade").json()["result"]["cards"][0]["id"] == "missing-cycle"
    assert (
        read([ids[2]], chapter="annual", year=2025).json()["result"]["segments"][0]["stage"]
        == "起运资料待补"
    )
    assert read([ids[0], ids[0]], chapter="relations").status_code == 422
    assert (
        client.post(
            endpoint, headers=outsider, json={"members": ids, "chapter": "relations"}
        ).status_code
        == 404
    )
    assert client.delete(f"{profiles}/{ids[1]}", headers=owner).status_code == 204
    assert read(ids[:2], chapter="relations").status_code == 404
    pair = read(ids[:2], chapter="relations", source_id=group["id"]).json()
    assert [m["name"] for m in pair["result"]["members"]] == ["甲", "乙"]
    assert (
        read([ids[1]], source_id=pair["id"]).json()["result"]["members"][0]["chart"]
        == pair["result"]["members"][1]["chart"]
    )
    assert read([ids[2]], source_id=pair["id"]).status_code == 404
    assert (
        client.post(
            endpoint, headers=outsider, json={"members": ids[:1], "source_id": group["id"]}
        ).status_code
        == 404
    )


def test_personal_bazi_reuses_the_current_snapshot_and_keeps_the_original_after_edit(client):
    owner = session_headers(register_user(client))
    profiles, endpoint = f"{API}/me/profiles", f"{API}/readings/bazi-study"
    profile = {
        "name": "子时样本",
        "birth": {"year": 1990, "month": 6, "day": 15, "birth_time": "23:40"},
        "details": {
            "gender": "男", "longitude": 116.4,
            "place_source": {"source": "manual", "precision": "coordinates"},
        },
    }
    created = client.post(profiles, headers=owner, json=profile)
    assert created.status_code == 201, created.text
    identifier = created.json()["id"]

    def read(**options):
        response = client.post(endpoint, headers=owner, json={"members": [identifier], **options})
        assert response.status_code == 200, response.text
        return response.json()

    original = read()
    member = original["result"]["members"][0]
    character = original["result"]["cards"][0]
    assert original["rules_version"] == "ziping-study-4"
    assert read()["id"] == original["id"]
    assert character["title"] == "我的特点" and "？" in character["text"]
    assert character["evidence"][0]["rule"] == "十神"
    assert [ref["pillar"] for ref in character["evidence"][0]["refs"]] == ["day", "month"]
    assert "藏" in character["evidence"][1]["value"]
    assert {card["id"] for card in original["result"]["cards"]} >= {"strength", "pattern", "elements"}

    annual = read(chapter="annual")
    assert read(chapter="annual", year=annual["result"]["year"])["id"] == annual["id"]
    before_birth = client.post(endpoint, headers=owner, json={
        "members": [identifier], "chapter": "annual", "year": 1989,
    })
    assert before_birth.status_code == 422 and "year_before_birth" in before_birth.text
    decade = read(chapter="decade")
    period = decade["result"]["period"]
    assert read(chapter="decade", cycle=period["start"])["id"] == decade["id"]
    following = decade["result"]["next_period"]
    assert following["start"] == period["end"]
    assert read(chapter="decade", cycle=following["start"])["id"] != decade["id"]

    late = read(boundary="late")
    assert late["id"] != original["id"]
    assert late["result"]["members"][0]["chart"]["pillars"]["day"] != member["chart"]["pillars"]["day"]
    solar = read(boundary="late", longitudes={identifier: 116.4})
    assert solar["id"] != late["id"]
    assert solar["result"]["members"][0]["chart"]["place_source"]["source"] == "manual"
    replay_headers = {**owner, "Idempotency-Key": str(uuid4())}
    replay_body = {"members": [identifier], "source_id": solar["id"], "chapter": "annual", "year": 2030}
    derived = client.post(endpoint, headers=replay_headers, json=replay_body)
    assert derived.status_code == 200, derived.text
    derived = derived.json()
    assert derived["request_data"]["boundary"] == "late"
    assert derived["request_data"]["longitudes"] == {identifier: 116.4}
    assert derived["result"]["members"] == solar["result"]["members"]
    assert client.post(endpoint, headers=replay_headers, json=replay_body).json()["id"] == derived["id"]

    profile["name"] = "修订档案"
    profile["birth"]["birth_time"] = "13:40"
    assert client.put(f"{profiles}/{identifier}", headers=owner, json=profile).status_code == 200
    modified = read()
    assert modified["id"] != original["id"]
    assert modified["result"]["members"][0]["name"] == "修订档案"
    assert read()["id"] == modified["id"]
    archive = client.get(f"{API}/readings/{original['id']}", headers=owner).json()
    assert archive["result"] == original["result"]
    historical = read(source_id=original["id"], boundary="late")
    assert historical["result"]["members"][0] == member
    assert read(source_id=original["id"])["id"] == historical["id"]


def test_bazi_study_group_counts_and_pair_directions_for_two_through_six_members(client):
    owner = session_headers(register_user(client))
    ids = []
    for i in range(7):
        reply = client.post(f"{API}/me/profiles", headers=owner, json={
            "name": f"对照样本{i + 1}", "birth": {"year": 1990 + i, "month": i + 1, "day": 12,
                                          "birth_time": None if i == 2 else "12:20"},
        })
        assert reply.status_code == 201, reply.text
        ids.append(reply.json()["id"])

    def read(selection):
        return client.post(f"{API}/readings/bazi-study", headers=owner, json={
            "members": selection, "chapter": "relations", "scene": "合作",
        })

    for size in range(2, 7):
        all_kinds = []
        for order in (ids[:size], ids[:size][::-1]):
            reply = read(order)
            assert reply.status_code == 200, reply.text
            result = reply.json()["result"]
            assert [item["id"] for item in result["members"]] == order
            assert [item["ids"] for item in result["pairs"]] == list(map(list, combinations(order, 2)))
            assert len(result["pairs"]) == size * (size - 1) // 2
            for pair in result["pairs"]:
                assert pair["partial"] == (ids[2] in pair["ids"])
                cards = pair.get("cards", result["cards"])
                directions = [card for card in cards if card["id"].startswith("from-")]
                assert [card["id"] for card in directions] == ["from-" + member_id for member_id in pair["ids"]]
                assert directions[0]["evidence"][0]["refs"] == [
                    {"member": member_id, "pillar": "day"} for member_id in pair["ids"]
                ]
            for theme in result["groups"]:
                assert len(theme["pairs"]) == len({frozenset(pair) for pair in theme["pairs"]})
            all_kinds.append({frozenset(pair["ids"]): set(pair["types"]) for pair in result["pairs"]})
        assert all_kinds[0] == all_kinds[1]
    duplicate = read([ids[0], ids[0]])
    too_many = read(ids)
    assert duplicate.status_code == too_many.status_code == 422
    assert duplicate.json()["error"]["code"] == "bazi_duplicate_members"
    assert too_many.json()["error"]["code"] == "bazi_relation_limit"


def test_synastry_reuses_owned_natal_birth_snapshot_after_profile_edit(client, monkeypatch):
    from app.readings import astro_places
    owner = session_headers(register_user(client))
    outsider = session_headers(register_user(client))

    def profile(headers, name, birth):
        response = client.post(f"{API}/me/profiles", json={"birth": birth, "name": name}, headers=headers)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    initial = {**BIRTH, "birth_time": "01:50:00", "timezone": "Asia/Shanghai"}
    city = astro_places.CITIES[1816670]
    place_source = {"source": "geonames", "precision": "city", "id": 1816670, "version": astro_places.CATALOG_VERSION}
    first = profile(owner, "旧本命", initial)
    second = profile(owner, "比较对象", BIRTH)
    natal_response = create_reading(client, "astro", {
        "birth": initial, "profile_id": first, "time_precision": "second", "latitude": city["latitude"],
        "longitude": city["longitude"], "place": "北京", "place_source": place_source,
    }, owner)
    assert natal_response.status_code == 200, natal_response.text
    natal = natal_response.json()
    edited = client.put(f"{API}/me/profiles/{first}", json={"name": "新档案", "birth": {**initial, "birth_time": "05:00"}}, headers=owner)
    assert edited.status_code == 200, edited.text
    monkeypatch.setattr(astro_places, "CATALOG_VERSION", "catalog-after-the-snapshot")
    member = {"profile_id": first, "natal_snapshot_id": natal["id"]}
    partner = {"profile_id": second}
    payload = {"first": member, "second": partner}
    key = uuid4().hex
    compared = create_reading(client, "match-astro", payload, owner, key)
    assert compared.status_code == 200, compared.text
    chart = compared.json()["result"]["members"][0]
    assert chart["natal_snapshot_id"] == natal["id"] and chart["chart"]["time_precision"] == "second"
    assert chart["birth"]["birth_time"] == "01:50:00"
    assert chart["location"]["place_source"] == place_source
    assert compared.json()["snapshot"]["configuration"]["members"][0]["natal_snapshot_id"] == natal["id"]
    assert chart["chart"]["planets"] == natal["result"]["planets"]
    reverse = create_reading(client, "match-astro", {"first": partner, "second": member}, owner)
    assert reverse.status_code == 200, reverse.text
    assert reverse.json()["result"]["members"][1] == {**chart, "slot": "B"}
    assert create_reading(client, "match-astro", {"first": {"profile_id": first}, "second": {**member, "profile_id": second}}, owner).status_code == 422
    impostor = {"profile_id": profile(outsider, "别人的甲", BIRTH), "natal_snapshot_id": natal["id"]}
    assert create_reading(client, "match-astro", {
        "first": impostor, "second": {"profile_id": profile(outsider, "别人的乙", BIRTH)},
    }, outsider).status_code == 404
    assert create_reading(client, "match-astro", payload, owner, key).json()["id"] == compared.json()["id"]


def test_synastry_directions_and_private_snapshot_survive_profile_delete(client):
    owner = session_headers(register_user(client))
    stranger = session_headers(register_user(client))

    def profile(name, birth):
        response = client.post(f"{API}/me/profiles", json={"birth": birth, "name": name}, headers=owner)
        assert response.status_code == 201, response.text
        return response.json()["id"]

    first = {
        "profile_id": profile("保密成员甲", BIRTH),
        "latitude": 39.9042, "longitude": 116.4074,
    }
    second_birth = {"year": 1994, "month": 2, "day": 3, "birth_time": "17:22"}
    second = {
        "profile_id": profile("保密成员乙", second_birth),
        "latitude": 31.2304, "longitude": 121.4737,
    }
    date_only = {"profile_id": profile("生时不详", {**second_birth, "birth_time": None})}
    payload = {"first": first, "second": second}
    key = uuid4().hex
    created = create_reading(client, "match-astro", payload, owner, key)
    assert created.status_code == 200, created.text
    entry = created.json()
    chart = entry["result"]
    assert [member["id"] for member in chart["members"]] == [first["profile_id"], second["profile_id"]]
    assert all(member["chart"]["ephemeris_version"] == chart["natal_version"] for member in chart["members"])
    assert {item["to"] for item in chart["overlays"]} == {"A", "B"}
    summaries = f"{API}/readings/summaries?kind=match-astro"
    summary = client.get(summaries, headers=owner).json()["items"][0]
    assert summary["id"] == entry["id"]
    assert summary["summary"] == "保密成员甲 × 保密成员乙 · " + chart["topic"]["label"]
    assert client.get(summaries, headers=stranger).json()["items"] == []

    swapped_response = create_reading(client, "match-astro", {"first": second, "second": first}, owner)
    assert swapped_response.status_code == 200, swapped_response.text
    swapped = swapped_response.json()["result"]
    assert {(row["first"], row["second"], tuple(row["separation"])) for row in chart["aspects"]} == {
        (row["second"], row["first"], tuple(row["separation"])) for row in swapped["aspects"]
    }
    assert {(row["to"], row["planet"], row["house"], tuple(row["cusps"])) for row in chart["overlays"]} == {
        ("A" if row["to"] == "B" else "B", row["planet"], row["house"], tuple(row["cusps"])) for row in swapped["overlays"]
    }
    thematic = create_reading(client, "match-astro", {**payload, "topic": "routine"}, owner).json()["result"]
    assert thematic["topic"]["id"] == "routine"
    assert sorted(thematic["aspects"], key=lambda row: row["id"]) == sorted(chart["aspects"], key=lambda row: row["id"])
    assert thematic["overlays"] == chart["overlays"]

    partial_response = create_reading(client, "match-astro", {"first": first, "second": date_only}, owner)
    assert partial_response.status_code == 200, partial_response.text
    partial = partial_response.json()["result"]
    assert partial["members"][1]["chart"]["mode"] == "date"
    assert not partial["members"][1]["chart"]["cusps"]
    assert partial["aspects"] and partial["uncertain_pairs"] > 0
    assert {row["to"] for row in partial["overlays"]} == {"A"}

    polar = {**second, "latitude": 69.6492, "longitude": 18.9553,
             "birth": {**second_birth, "timezone": "Europe/Oslo"}, "place": "特罗姆瑟"}
    polar_pair = create_reading(client, "match-astro", {**payload, "second": polar}, owner).json()["result"]
    assert polar_pair["members"][1]["chart"]["cusps"] == []
    assert "高纬度" in polar_pair["members"][1]["missing_houses"]
    assert {item["to"] for item in polar_pair["overlays"]} == {"A"}
    equal_pair = create_reading(client, "match-astro", {**payload, "second": polar, "house_system": "equal"}, owner).json()["result"]
    assert len(equal_pair["members"][1]["chart"]["cusps"]) == 12

    path = f"{API}/readings/{entry['id']}"
    assert create_reading(client, "match-astro", payload, stranger).status_code == 404
    assert client.get(path, headers=stranger).status_code == 404
    assert client.delete(f"{API}/me/profiles/{second['profile_id']}", headers=owner).status_code == 204
    assert create_reading(client, "match-astro", payload, owner, key).json()["result"] == chart
    assert create_reading(client, "match-astro", payload, owner).status_code == 404
    assert client.get(path, headers=owner).json()["result"] == chart
    assert client.put(path, json={"saved": True}, headers=owner).status_code == 200
    history = client.get(f"{API}/readings/summaries?kind=match-astro&saved=true&search=保密成员乙", headers=owner)
    assert [row["id"] for row in history.json()["items"]] == [entry["id"]]
    share = client.post(f"{API}/shares", json={"reading_id": entry["id"]}, headers=owner)
    assert share.status_code == 201
    public = client.get(f"{API}/shares/{share.json()['id']}")
    assert public.status_code == 200
    assert "保密成员乙" not in public.text and "birth" not in public.text


def test_agent_uses_scoped_facts_and_keeps_old_evidence_after_context_changes(client, question_model):
    owner, other = (session_headers(register_user(client)) for _ in range(2))
    first = create_reading(
        client, "tarot", {"question": "合成样本的旧资料", "positions": [12]}, owner,
    ).json()
    second = create_reading(client, "tarot", {"question": "换源后的合成样本"}, owner).json()
    compose = f"{API}/ai/conversations"
    denied = client.post(compose, headers=other, json={"role": "tarot", "reading_id": first["id"]})
    assert denied.status_code == 404
    session = client.post(compose, headers=owner, json={"role": "tarot", "reading_id": first["id"]}).json()
    metadata = f"{compose}/{session['id']}"
    source_id = first["id"] + "#/cards/0"
    card = first["result"]["cards"][0]
    outbound = []

    def model(messages, info):
        outbound.append(str(messages))
        returned = {part.tool_name: part.content for msg in messages for part in msg.parts if isinstance(part, ToolReturnPart)}
        if "read_snapshot" not in returned:
            return ModelResponse(parts=[ToolCallPart("read_snapshot", {})])
        if "read_evidence" not in returned:
            assert any(item["id"] == source_id for item in returned["read_snapshot"]["evidence"])
            return ModelResponse(parts=[ToolCallPart("read_evidence", {"source_id": source_id})])
        assert card["name"] in returned["read_evidence"]["value"]
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {
            "text": "先按保存的牌位核对", "source_ids": [first["id"]],
            "points": [{"text": card["name"], "source_ids": [source_id]}],
            "follow_up": "你最想先核对哪一点？",
        })])

    client.app.state.agent = build_agent(AsyncOpenAI(api_key="unit-testing"), "test-model")
    request = {"client_message_id": str(uuid4()), "text": "旧轮问题只属于旧资料", "task": "reading"}
    with client.app.state.agent.override(model=FunctionModel(model)):
        response = event_payloads(client.post(metadata + "/turns", headers=owner, json=request))[-1]
    assert len(outbound) == 3
    assert response["status"] == "complete", response
    reply = response["reply"]
    assert reply["points"][0]["source_ids"] == [source_id]
    assert reply["citations"][1]["pointer"] == "/cards/0"
    assert reply["citations"][1]["reading_id"] == first["id"]
    citation_path = f"{metadata}/turns/{request['client_message_id']}/citation"
    citation_params = {"source_id": source_id}
    assert client.get(citation_path, headers=owner, params=citation_params).json() == reply["citations"][1]
    assert client.get(citation_path, headers=other, params=citation_params).status_code == 404
    assert client.get(citation_path, headers=owner, params={"source_id": second["id"]}).status_code == 404

    assert client.put(metadata, headers=owner, json={"reading_id": second["id"]}).status_code == 200
    assert client.get(citation_path, headers=owner, params=citation_params).json() == reply["citations"][1]
    stale = client.post(metadata + "/turns", headers=owner, json={**request,
        "client_message_id": str(uuid4()), "reference_reading_id": first["id"],
    })
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "turn_source_changed"
    assert client.delete(f"{API}/readings/{first['id']}", headers=owner).status_code == 204
    assert client.get(citation_path, headers=owner, params=citation_params).status_code == 404
    assert client.get(metadata + "/turns", headers=owner).json()[0]["reply"] == reply

    sent = []

    def invalid_source(messages, info):
        sent.append(str(messages))
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {
            "text": "请求引用旧资料", "source_ids": [source_id],
        })])

    bad_request = {**request, "text": "当前资料的牌位？", "client_message_id": str(uuid4())}
    with client.app.state.agent.override(model=FunctionModel(invalid_source)):
        bad = event_payloads(client.post(metadata + "/turns", headers=owner, json=bad_request))[-1]
    assert bad["status"] == "failed" and bad["error_code"] == "model_unverified"
    assert "旧轮问题只属于旧资料" not in sent[0]
    assert client.put(metadata, headers=owner, json={"reading_id": None}).status_code == 200
    retry = client.post(metadata + "/turns", headers=owner, json={**bad_request, "retry": True})
    assert retry.status_code == 409
    assert retry.json()["error"]["code"] == "turn_source_changed"
    missing = {**request, "client_message_id": str(uuid4())}
    assert event_payloads(client.post(metadata + "/turns", headers=owner, json=missing))[-1]["reply"]["needs_input"]


def test_agent_diviner_astrologer_and_report_support_their_verified_readings(client):
    owner = session_headers(register_user(client))
    listed = {role["id"]: role for role in client.get(f"{API}/ai/roles").json()}
    assert "dice" in listed["diviner"]["reading_kinds"] and "dice" not in listed["astrologer"]["reading_kinds"]
    assert "match-astro" in listed["astrologer"]["reading_kinds"] and listed["report"]["example"]
    expected = {
        "liuyao": ("diviner", {"lines": [9, 7, 7, 7, 7, 7]}, "/lines/0"),
        "oracle": ("diviner", {}, "/verse"),
        "dice": ("diviner", {}, "/faces/0"),
        "astro": ("astrologer", {"birth": BIRTH, "latitude": 31.23, "longitude": 121.47}, "/planets/0"),
        "bazi": ("report", {"birth": BIRTH}, "/pillars/day"),
    }
    client.app.state.agent = build_agent(AsyncOpenAI(api_key="unit-testing"), "test-model")
    for kind, (role, payload, pointer) in expected.items():
        reading = create_reading(client, kind, payload, owner)
        assert reading.status_code == 200, reading.text
        reading = reading.json()
        root = reading["id"]
        source_id = root + "#" + pointer
        session = client.post(f"{API}/ai/conversations", headers=owner, json={"role": role, "reading_id": root})
        assert session.status_code == 201, session.text

        def model(messages, info):
            tools = {part.tool_name: part.content for msg in messages for part in msg.parts if isinstance(part, ToolReturnPart)}
            if "read_snapshot" not in tools:
                return ModelResponse(parts=[ToolCallPart("read_snapshot", {})])
            assert any(item["id"] == source_id for item in tools["read_snapshot"]["evidence"])
            if "read_evidence" not in tools:
                return ModelResponse(parts=[ToolCallPart("read_evidence", {"source_id": source_id})])
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {
                "text": tools["read_evidence"]["title"], "source_ids": [root, source_id],
            })])

        with client.app.state.agent.override(model=FunctionModel(model)):
            sent = client.post(f"{API}/ai/conversations/{session.json()['id']}/turns", headers=owner, json={
                "client_message_id": str(uuid4()), "text": "核对这次结果所用依据", "task": "reading",
            })
        turn = event_payloads(sent)[-1]
        assert turn["status"] == "complete", (kind, turn)
        assert turn["reply"]["citations"][1]["pointer"] == pointer


def test_agent_can_read_comparison_and_transit_without_private_birth_fields(client):
    owner = session_headers(register_user(client))
    coordinates = {"latitude": 51.5074, "longitude": -0.1278}
    first_birth = {"year": 2000, "month": 1, "day": 1, "birth_time": "12:00", "timezone": "UTC"}
    second_birth = {**first_birth, "year": 2002, "month": 9}
    profiles = [
        client.post(f"{API}/me/profiles", headers=owner, json={"name": name, "birth": birth}).json()["id"]
        for name, birth in (("合成成员甲", first_birth), ("合成成员乙", second_birth))
    ]
    compare = {
        "first": {"profile_id": profiles[0], **coordinates}, "second": {"profile_id": profiles[1], **coordinates},
    }
    chart = create_reading(client, "astro", {"birth": first_birth, **coordinates}, owner).json()
    rows = [
        ("match-astro", compare, "/members/0/chart/planets/0", "astrologer"),
        ("astro-transit", {"natal_id": chart["id"], "instant": "2025-01-15T12:00:00Z", "days": 1},
         "/natal/planets/0", "astrologer"),
        ("advanced-astro", {"first": compare["first"], "method": "secondary", "target_date": "2025-01-15"},
         "/chart/planets/0", "report"),
    ]
    client.app.state.agent = build_agent(AsyncOpenAI(api_key="unit-testing"), "test-model")
    for kind, payload, pointer, role in rows:
        saved = create_reading(client, kind, payload, owner)
        assert saved.status_code == 200, saved.text
        root = saved.json()["id"]
        anchor = f"{API}/ai/conversations"
        conversation = client.post(anchor, headers=owner, json={"role": role, "reading_id": root}).json()["id"]

        def model(messages, info):
            returned = {part.tool_name: part.content for msg in messages for part in msg.parts if isinstance(part, ToolReturnPart)}
            if "read_snapshot" not in returned:
                return ModelResponse(parts=[ToolCallPart("read_snapshot", {})])
            facts = returned["read_snapshot"]["evidence"]
            assert root + "#" + pointer in [item["id"] for item in facts]
            projected = json.dumps(returned["read_snapshot"], ensure_ascii=False)
            assert "合成成员" not in projected and "birth_snapshot" not in projected
            assert "51.5074" not in projected and "-0.1278" not in projected
            if "read_evidence" not in returned:
                return ModelResponse(parts=[ToolCallPart("read_evidence", {"source_id": root + "#" + pointer})])
            return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {
                "text": "本轮读取了太阳黄经", "source_ids": [root, root + "#" + pointer],
            })])

        with client.app.state.agent.override(model=FunctionModel(model)):
            result = event_payloads(client.post(f"{anchor}/{conversation}/turns", headers=owner, json={
                "client_message_id": str(uuid4()), "text": "太阳黄经是多少？", "task": "reading",
            }))[-1]
        assert result["status"] == "complete", (kind, result)
        assert result["reply"]["citations"][1]["pointer"] == pointer


def test_dream_review_scopes_model_sources_and_keeps_independent_conversations(client):
    owner, other = (session_headers(register_user(client)) for _ in range(2))
    payload = {"text": "陌生的同事在海边。原文保密尾句。", "mood": "好奇", "topic": "日常"}
    key = uuid4().hex
    for invalid in ("  ", "梦" * 1001):
        assert create_reading(client, "dream", {**payload, "text": invalid}, owner).status_code == 422
    entry = create_reading(client, "dream", payload, owner, key).json()
    assert create_reading(client, "dream", payload, owner, key).json()["id"] == entry["id"]
    assert entry["result"] == {
        "mood": "好奇", "topic": "日常", "fragments": ["陌生的同事在海边。", "原文保密尾句。"],
        "people": ["同事"],
    }
    compose = f"{API}/ai/conversations"
    clues = {
        "scenes": "窗外下雨", "people": "没有看见人物", "feelings": "轻松",
        "include_original": False, "include_topic": False,
    }
    choice = {"role": "dream", "reading_id": entry["id"], "dream_context": clues}
    assert client.post(compose, headers=other, json=choice).status_code == 404
    first = client.post(compose, headers=owner, json=choice)
    assert first.status_code == 201, first.text
    second = client.post(compose, headers=owner, json={
        **choice, "dream_context": {**clues, "people": "家人", "include_original": True, "include_topic": True},
    })
    assert second.status_code == 201, second.text
    first_path, second_path = (compose + "/" + response.json()["id"] for response in (first, second))
    assert first_path != second_path
    assert client.get(first_path, headers=owner).json()["dream_context"] == clues

    outbound = []

    def model(messages, info):
        outbound.append(str(messages))
        returned = {
            part.tool_name: part.content for message in messages for part in message.parts
            if isinstance(part, ToolReturnPart)
        }
        if "read_snapshot" not in returned:
            return ModelResponse(parts=[ToolCallPart("read_snapshot", {})])
        assert returned["read_snapshot"]["snapshot"]["result"] == {
            "scenes": "窗外下雨", "people": "没有看见人物", "feelings": "轻松",
        }
        if "read_reference" not in returned:
            return ModelResponse(parts=[ToolCallPart("read_reference", {"source_id": "dream-water"})])
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {
            "text": "本人提供的画面是窗外下雨。可能的联想可以从记得的雨声谈起。",
            "source_ids": [entry["id"], "dream-water"],
        })])

    client.app.state.agent = build_agent(AsyncOpenAI(api_key="unit-testing"), "test-model")
    message = {"client_message_id": str(uuid4()), "text": "帮我整理这段梦", "task": "reading"}
    with client.app.state.agent.override(model=FunctionModel(model)):
        answer = event_payloads(client.post(first_path + "/turns", headers=owner, json=message))[-1]
    assert answer["status"] == "complete", answer
    assert [item["id"] for item in answer["reply"]["citations"]] == [entry["id"], "dream-water"]
    assert "原文保密尾句" not in "".join(outbound)
    assert client.get(second_path + "/turns", headers=owner).json() == []
    assert client.get(second_path, headers=owner).json()["dream_context"]["people"] == "家人"

    def model_with_original(messages, info):
        for item in messages:
            for part in item.parts:
                if isinstance(part, ToolReturnPart) and part.tool_name == "read_snapshot":
                    authorized = part.content["snapshot"]["result"]
                    assert authorized["text"] == payload["text"] and authorized["topic"] == payload["topic"]
                    assert authorized["people"] == "家人"
                    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {
                        "text": "已核对你选用的原文和主题。", "source_ids": [entry["id"]],
                    })])
        return ModelResponse(parts=[ToolCallPart("read_snapshot", {})])

    with client.app.state.agent.override(model=FunctionModel(model_with_original)):
        second_answer = event_payloads(client.post(second_path + "/turns", headers=owner, json=message))[-1]
    assert second_answer["status"] == "complete", second_answer
    assert client.get(first_path + "/turns", headers=owner).json()[0]["reply"] == answer["reply"]

    public = client.post(f"{API}/shares", headers=owner, json={"reading_id": entry["id"]})
    excerpt = client.get(f"{API}/shares/{public.json()['id']}").text
    assert all(value not in excerpt for value in ("原文保密尾句", "同事", "好奇", "日常"))
    assert client.delete(f"{API}/readings/{entry['id']}", headers=owner).status_code == 204
    assert client.get(first_path + "/turns", headers=owner).json()[0]["reply"] == answer["reply"]


def test_stop_dream_turn_preserves_saved_private_record(client, monkeypatch):
    import asyncio
    from threading import Event

    owner = session_headers(register_user(client))
    dream = create_reading(client, "dream", {"text": "我梦到赶车。", "mood": "紧张"}, owner).json()
    created = client.post(f"{API}/ai/conversations", headers=owner, json={
        "role": "dream", "reading_id": dream["id"], "dream_context": {"scenes": "我梦到赶车。"},
    })
    assert created.status_code == 201, created.text
    turns = f"{API}/ai/conversations/{created.json()['id']}/turns"
    message = {"client_message_id": str(uuid4()), "text": "整理画面", "task": "reading"}
    turn = turns + "/" + message["client_message_id"]
    started = Event()

    async def paused_model(state, context):
        started.set()
        await asyncio.Event().wait()

    client.app.state.agent = object()
    monkeypatch.setattr("app.agent.router.run_model", paused_model)
    with ThreadPoolExecutor() as pool:
        pending = pool.submit(client.post, turns, headers=owner, json=message)
        assert started.wait(timeout=5)
        active = client.get(turn, headers=owner).json()
        stopped = client.put(turn + "/stop", headers=owner, json={"attempt_id": active["attempt_id"]})
        assert stopped.status_code == 200, stopped.text
        assert stopped.json()["status"] == "stopped"
        assert event_payloads(pending.result(timeout=5))[-1]["status"] == "stopped"
    assert client.get(turn, headers=owner).json()["reply"] is None
    assert client.get(f"{API}/readings/{dream['id']}", headers=owner).status_code == 200


def test_private_roles_retirement_keeps_owner_snapshots(client):
    owner_response, stranger_response = register_user(client), register_user(client)
    owner, stranger = session_headers(owner_response), session_headers(stranger_response)
    account_id = UUID(owner_response.json()["account"]["id"])
    base = f"{API}/ai/private-roles"
    role_id, room_id, message_id = uuid4(), uuid4(), uuid4()
    key = {**owner, "Idempotency-Key": uuid4().hex}
    profile = {
        "name": "晨星札记", "domain": "tarot", "avatar": "astrologer",
        "opening": "一起看当次的牌。", "expertise": "用生活例子解释逆位", "questions": ["什么是逆位？"],
    }
    old_snapshot = {**profile, "id": str(role_id), "version": 2}
    execute_in_test_db(client, insert(PrivateRole).values(id=role_id, account_id=account_id,
                                                         creation_key=key["Idempotency-Key"], profile=profile, version=2))
    execute_in_test_db(client, insert(Conversation).values(id=room_id, account_id=account_id,
                                                          role="tarot", title="一次对话", role_snapshot=old_snapshot))
    execute_in_test_db(client, insert(Turn).values(id=uuid4(), client_message_id=message_id, attempt_id=uuid4(),
        conversation_id=room_id, question="怎样理解逆位？", task="general", status="complete",
        lease_until=utc_now(), reply={"text": "可以从当时的处境读起。"}))
    path = base + "/" + str(role_id)
    assert client.post(base, json=profile, headers=key).json() == old_snapshot
    response = client.post(base, json=profile, headers={**owner, "Idempotency-Key": uuid4().hex})
    assert response.status_code == 410 and response.json()["error"]["code"] == "private_role_retired"
    assert client.get(base, headers=owner).json() == [old_snapshot]
    assert client.get(base, headers=stranger).json() == []
    assert client.put(path, json={**profile, "name": "新名字"}, headers=owner).status_code == 410
    assert client.put(path, json=profile, headers=stranger).status_code == 404
    conversations = f"{API}/ai/conversations"
    room = f"{conversations}/{room_id}"
    assert client.post(conversations, json={"role": "tarot", "private_role_id": str(role_id)}, headers=owner).status_code == 410
    assert client.delete(path, headers=owner).status_code == 204
    assert client.get(room, headers=owner).json()["role_snapshot"] == old_snapshot
    assert client.get(room, headers=stranger).status_code == 404
    assert client.get(room + "/turns", headers=owner).json()[0]["reply"]["text"] == "可以从当时的处境读起。"
    turn = client.post(room + "/turns", headers=owner, json={"client_message_id": str(uuid4()), "text": "继续聊"})
    assert turn.status_code == 409 and turn.json()["error"]["code"] == "private_role_retired"


def test_official_room_read_only_entry_concurrent_first_turn_and_archive(client, monkeypatch):
    from app.agent import router as agent_router
    from app.agent.schemas import Reply

    monkeypatch.setattr(agent_router, "ask_for_input", lambda context: Reply(text="先把问题写成一句话。"))
    owner, other = (session_headers(register_user(client)) for _ in range(2))
    room = f"{API}/ai/roles/tarot/room"
    history = f"{API}/ai/conversations"
    for _ in range(10):
        assert client.get(room, headers=owner).json() == {"conversation_id": None, "archived_id": None}
    assert not client.get(history, headers=owner).json()

    jobs = [{"client_message_id": str(uuid4()), "text": f"第{i}个问题", "stream_version": 1} for i in range(2)]
    def send(job):
        return event_payloads(client.post(room + "/turns", headers=owner, json=job))[-1]

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(send, jobs)
    rid = first["conversation_id"]
    assert rid == second["conversation_id"]
    assert first == send(jobs[0])
    assert client.get(room, headers=owner).json()["conversation_id"] == rid
    assert client.get(room, headers=other).json()["conversation_id"] is None
    assert client.get(f"{API}/ai/roles/diviner/room", headers=owner).json()["conversation_id"] is None
    old = f"{history}/{rid}"
    assert len(client.get(old + "/turns", headers=owner).json()) == 2
    assert client.get(old + "/turns", headers=other).status_code == 404
    assert client.put(old, headers=owner, json={"archived": True}).json()["archived"]
    assert client.get(room, headers=owner).json() == {"conversation_id": None, "archived_id": rid}
    new = send({"client_message_id": str(uuid4()), "text": "从这里开始"})["conversation_id"]
    assert new != rid
    assert client.put(old, headers=owner, json={"archived": False}).status_code == 200
    assert client.get(room, headers=owner).json()["conversation_id"] == new
    assert len(client.get(old + "/turns", headers=owner).json()) == 2


def test_conversation_archive_search_and_owned_turn_recovery(client):
    owner, stranger = (session_headers(register_user(client)) for _ in range(2))
    root = f"{API}/ai/conversations"
    created = client.post(root, headers=owner, json={"role": "tarot", "title": "阶段复盘 100% _"})
    assert created.status_code == 201 and created.json()["archived"] is False
    conversation = f"{root}/{created.json()['id']}"
    turn = {"client_message_id": str(uuid4()), "task": "reading", "text": "这张牌是什么？"}
    saved = event_payloads(client.post(conversation + "/turns", headers=owner, json=turn))[-1]
    summary = saved["reply"]["text"][:160]
    assert client.get(root, headers=owner, params={"search": summary[:10]}).json()[0]["latest_message"] == summary
    endpoint = f"{conversation}/turns/{turn['client_message_id']}"
    assert client.get(endpoint, headers=stranger).status_code == 404
    assert client.get(endpoint, headers=owner).json() == saved
    assert client.put(endpoint + "/stop", headers=owner, json={"attempt_id": str(uuid4())}).status_code == 409
    assert client.put(endpoint + "/stop", headers=owner, json={"attempt_id": saved["attempt_id"]}).json() == saved
    assert client.put(conversation, headers=owner, json={"archived": True, "title": "归档复盘 100% _"}).json()["archived"]
    assert client.get(root, headers=owner).json() == []
    assert client.get(root, params={"archived": True, "search": "%"}, headers=owner).json()[0]["id"] == created.json()["id"]
    assert client.get(root, params={"archived": True, "search": "塔罗师"}, headers=stranger).json() == []
    blocked = client.post(conversation + "/turns", headers=owner, json={**turn, "client_message_id": str(uuid4())})
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "conversation_archived"
    assert event_payloads(client.post(conversation + "/turns", headers=owner, json=turn)) == [saved]
    assert not client.put(conversation, headers=owner, json={"archived": False}).json()["archived"]
    assert client.delete(conversation, headers=owner).status_code == 204
    assert client.get(endpoint, headers=owner).status_code == 404


def test_topic_reports_read_the_same_source_through_different_questions(client):
    from app.readings.report_topics import TOPIC_REPORTS

    root = f"{API}/reports"
    catalog = {item["id"]: item for item in client.get(f"{root}/templates").json()}
    assert len(catalog) == 13
    assert catalog["ziwei"]["source_kind"] == "ziwei" and catalog["ziwei"]["base_available"]
    for template in catalog:
        reply = client.get(f"{root}/templates/{template}/example")
        assert reply.status_code == 200, reply.text
        preview = reply.json()
        spec = TOPIC_REPORTS.get(template)
        assert catalog[template]["topic"] == (spec.topic if spec else None)
        assert catalog[template]["sample_summary"] == preview["sections"][0]["content"]
        assert preview["source"]["reading_id"] is None
        assert preview["source"]["next_action"]
        assert all(part["evidence"] for part in preview["sections"])
        if template == "choice-clarity":
            assert "决策依据" in preview["sections"][0]["evidence"][0]["label"]
            assert "试做新项目" in preview["sections"][0]["content"]
            assert sum((item.get("path") or "").startswith("/cards/") for item in preview["sections"][0]["evidence"]) == 3
        if template == "today-focus":
            assert preview["sections"][0]["content"] == preview["sections"][0]["evidence"][1]["excerpt"]
            assert preview["source"]["reading_day"] == preview["sections"][0]["evidence"][2]["excerpt"]

    owner, stranger = (session_headers(register_user(client)) for _ in range(2))
    assert client.post(f"{API}/me/benefits/trial", headers=owner).status_code == 200
    source = {"birth": BIRTH, "latitude": 39.9, "longitude": 116.4}
    reading = create_reading(client, "astro", source, owner).json()
    data = {"reading_id": reading["id"], "template": "love-style", "template_version": catalog["love-style"]["version"]}
    headers = {**owner, "Idempotency-Key": uuid4().hex}
    assert client.post(root, headers={**stranger, "Idempotency-Key": uuid4().hex}, json=data).status_code == 404
    assert client.post(root, headers={**owner, "Idempotency-Key": uuid4().hex}, json={
        **data, "template": "today-focus",
    }).status_code == 422
    first = client.post(root, headers=headers, json=data)
    assert first.status_code == 200, first.text
    assert client.post(root, headers=headers, json=data).json()["id"] == first.json()["id"]
    second = client.post(root, headers={**owner, "Idempotency-Key": uuid4().hex}, json={
        **data, "template": "self-pattern",
    })
    assert second.status_code == 200, second.text
    assert first.json()["sections"][0]["content"] != second.json()["sections"][0]["content"]
    assert [item["label"] for item in first.json()["sections"][0]["evidence"]] == ["月亮", "金星"]
    assert [item["label"] for item in second.json()["sections"][0]["evidence"]] == ["太阳", "月亮"]


def test_report_catalog_examples_generation_replay_and_revocation(client, monkeypatch):
    from app.readings import reports

    owner, stranger = (session_headers(register_user(client)) for _ in range(2))
    assert client.post(f"{API}/me/benefits/trial", headers=owner).status_code == 200
    root = f"{API}/reports"
    catalog = {row["id"]: row for row in client.get(f"{root}/templates").json()}
    sources = {
        "tarot": {"spread_id": "timeline", "positions": [2, 17, 31]},
        "liuyao": {"lines": [7, 8, 7, 8, 9, 7]},
        "bazi": {"birth": BIRTH},
        "astro": {"birth": BIRTH, "latitude": 39.9, "longitude": 116.4},
    }
    results = {}
    for template, payload in sources.items():
        example = client.get(f"{root}/templates/{template}/example")
        assert example.status_code == 200, example.text
        assert all(section["evidence"] for section in example.json()["sections"])
        assert example.json()["source"]["reading_id"] is None
        response = create_reading(client, template, payload, owner)
        assert response.status_code == 200, response.text
        reading_id = response.json()["id"]
        data = {"reading_id": reading_id, "template": template, "template_version": catalog[template]["version"]}
        headers = {**owner, "Idempotency-Key": uuid4().hex}
        denied = client.post(root, headers={**headers, **stranger}, json=data)
        assert denied.status_code == 404
        if template == "tarot":
            with ThreadPoolExecutor(max_workers=3) as pool:
                generated = list(pool.map(lambda _: client.post(root, headers=headers, json=data), range(3)))
            assert all(row.status_code == 200 for row in generated), [row.text for row in generated]
            assert len({row.json()["id"] for row in generated}) == 1
            response = generated[0]
        else:
            response = client.post(root, headers=headers, json=data)
        assert response.status_code == 200, response.text
        report = response.json()
        assert report["source"]["reading_id"] == reading_id
        assert report["source"]["version"]
        assert all(section["evidence"] for section in report["sections"])
        assert client.post(root, headers=headers, json={**data, "template_version": "obsolete"}).status_code == 409
        results[template] = (report, data, headers)

    assert {row["id"] for row in client.get(root, headers=owner).json()} == {value[0]["id"] for value in results.values()}
    report, data, headers = results["tarot"]
    path = f"{root}/{report['id']}"
    assert client.post(path + "/polish", headers=stranger).status_code == 404
    assert client.post(path + "/polish", headers=owner).status_code == 503
    client.app.state.agent = object()

    async def invalid_polish(request, evidence):
        return reports.PolishedReport(notes=[reports.PolishedNote(text="模拟生成", evidence_ids=["invalid"])])

    monkeypatch.setattr(reports, "polish_text", invalid_polish)
    assert client.post(path + "/polish", headers=owner).status_code == 502
    assert client.get(path, headers=owner).json()["polish"] is None

    async def valid_polish(request, evidence):
        return reports.PolishedReport(notes=[reports.PolishedNote(text="先从第一张牌所在的牌位开始。", evidence_ids=[evidence[0]["id"]])])

    monkeypatch.setattr(reports, "polish_text", valid_polish)
    polished = client.post(path + "/polish", headers=owner)
    assert polished.status_code == 200, polished.text
    assert client.get(path, headers=owner).json()["sections"] == report["sections"]
    assert client.get(path, headers=owner).json()["polish"] == polished.json()

    shares = f"{API}/shares"
    share = client.post(shares, headers=owner, json={"report_id": report["id"]})
    assert share.status_code == 201, share.text
    public = shares + "/" + share.json()["id"]
    assert client.get(public).status_code == 200
    assert client.delete(f"{API}/readings/{data['reading_id']}", headers=owner).status_code == 204
    assert client.get(public).status_code == 404
    assert client.post(shares, headers=owner, json={"report_id": report["id"]}).status_code == 409
    assert client.post(root, headers=headers, json=data).json()["id"] == report["id"]
    assert client.get(path, headers=owner).json()["reading_id"] is None
    liuyao = results["liuyao"][0]
    share = client.post(shares, headers=owner, json={"report_id": liuyao["id"]}).json()
    assert client.delete(f"{root}/{liuyao['id']}", headers=owner).status_code == 204
    assert client.get(f"{shares}/{share['id']}").status_code == 404


def test_report_topics_use_saved_source_fields_and_history_filters(client, monkeypatch):
    from app.readings import reports

    root = f"{API}/reports"
    first, second, outsider = (session_headers(register_user(client)) for _ in range(3))

    def read(kind, data, owner):
        response = create_reading(client, kind, data, owner)
        assert response.status_code == 200, response.text
        return response.json()

    def profile(name, birth):
        response = client.post(f"{API}/me/profiles", headers=first, json={"name": name, "birth": birth})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    person = profile("报告核验甲", BIRTH)
    another = profile("报告核验乙", {"year": 1995, "month": 9, "day": 24})
    astro = read("astro", {"birth": BIRTH, "profile_id": person, "latitude": 39.9, "longitude": 116.4}, first)
    career = read("bazi", {"birth": BIRTH}, second)
    pair = read("match-bazi", {"first_id": person, "second_id": another}, first)
    choices = read("tarot", {"spread_id": "choices", "positions": [2, 17, 30], "draw_id": str(uuid4()),
                              "choices": ["方案甲", "方案乙"], "choice_criterion": "联验共同标准"}, second)
    daily_response = client.post(f"{API}/readings/daily-tarot?timezone=Asia%2FShanghai", headers=second)
    assert daily_response.status_code == 200, daily_response.text
    daily = daily_response.json()
    cases = [
        ("love-style", astro, first), ("self-pattern", astro, first), ("social-boundary", pair, first),
        ("career-direction", career, second), ("choice-clarity", choices, second), ("today-focus", daily, second),
    ]
    generated = {}
    for template, source, owner in cases:
        key = {**owner, "Idempotency-Key": uuid4().hex}
        data = {"reading_id": source["id"], "template": template, "template_version": reports.VERSION}
        response = client.post(root, headers=key, json=data)
        assert response.status_code == 200, response.text
        report = response.json()
        assert report["source"]["version"] == source["rules_version"]
        assert report["source"]["reading_id"] == source["id"] and report["source"]["next_action"]
        for chapter in report["sections"]:
            assert chapter["evidence"] and any(row["path"] for row in chapter["evidence"]), (template, chapter)
            for item in chapter["evidence"]:
                if not item["path"]:
                    continue
                value = source["result"]
                for field in item["path"].lstrip("/").split("/"):
                    value = value[int(field)] if isinstance(value, list) else value[field]
                if isinstance(value, str):
                    assert value in item["excerpt"], (template, item)
        generated[template] = (report, data, key)

    choice_report, data, key = generated["choice-clarity"]
    assert choice_report["sections"][0]["evidence"][0]["excerpt"] == "联验共同标准"
    assert generated["today-focus"][0]["source"]["reading_day"] == daily["request_data"]["date"]
    page = client.get(root, headers=second, params={"search": "联验共同标准", "category": "塔罗", "limit": 1})
    assert page.status_code == 200, page.text
    assert [item["id"] for item in page.json()] == [choice_report["id"]]
    assert client.get(root, headers=second, params={"search": "联验共同标准", "offset": 1}).json() == []
    assert client.get(root, headers=outsider, params={"search": "联验共同标准"}).json() == []
    assert client.get(root + "/" + choice_report["id"], headers=outsider).status_code == 404
    with monkeypatch.context() as patch:
        patch.setattr(reports, "VERSION", "next")
        assert client.post(root, headers=key, json=data).json() == choice_report
        old_version = client.post(root, headers={**second, "Idempotency-Key": uuid4().hex}, json=data)
        assert old_version.status_code == 409 and old_version.json()["error"]["code"] == "report_template_changed"
        conflict = client.post(root, headers=key, json={**data, "template_version": "next"})
        assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "idempotency_conflict"
    ledger = client.get(f"{API}/me/benefits/usage?kind=report", headers=second).json()
    assert len(ledger) == 3 and {item["state"] for item in ledger} == {"consumed"}
    public = client.post(f"{API}/shares", headers=second, json={"report_id": choice_report["id"]})
    assert public.status_code == 201, public.text
    share_path = f"{API}/shares/{public.json()['id']}"
    visitor = client.get(share_path)
    assert visitor.headers["cache-control"] == "no-store" and "联验共同标准" not in visitor.text
    assert client.delete(share_path, headers=second).status_code == 204
    assert client.get(share_path).status_code == 404

    assert client.put(f"{API}/me/profiles/{person}/birth-settings", headers=first, json={"birth_time": "15:35"}).status_code == 200
    old = generated["love-style"][0]
    assert client.get(root + "/" + old["id"], headers=first).json() == old



def test_culture_favorites_only_restore_catalog_entries(client):
    owner = session_headers(register_user(client))
    endpoint = f"{API}/me/favorites"
    for view, entry in (("face", "brows"), ("palm", "middle")):
        target = {"category": "catalog", "view": view, "entry": entry}
        saved = client.put(endpoint, headers=owner, json={"target": target, "title": "本机临时说明"})
        assert saved.status_code == 204
    items = client.get(endpoint, headers=owner).json()
    assert {(item["target"]["view"], item["target"]["entry"], item["title"]) for item in items} == {
        ("face", "brows", "面相文化图鉴 · 印堂"), ("palm", "middle", "手相文化图鉴 · 智慧线"),
    }
    for item in items:
        assert {key for key, value in item["target"].items() if value is not None} == {"category", "view", "entry"}
    missing = {"category": "catalog", "view": "face", "entry": "middle"}
    assert client.put(endpoint, headers=owner, json={"target": missing, "title": "智慧线"}).status_code == 404


def test_personality_profile_is_an_owned_snapshot_and_replay_survives_deletion(client):
    owner = session_headers(register_user(client))
    profile = client.post(f"{API}/me/profiles", headers=owner, json={
        "name": "作答对象", "birth": BIRTH, "details": {"relation": "朋友"},
    }).json()
    bank = client.get(f"{API}/personality/catalog").json()
    source = {"version": bank["version"], "order": [q["id"] for q in bank["questions"]],
              "answers": {q["id"]: int(q["reverse"]) for q in bank["questions"]}, "profile_id": profile["id"]}
    key = uuid4().hex
    response = create_reading(client, "mbti", source, owner, key)
    assert response.status_code == 200
    item = response.json()
    context = item["snapshot"]["configuration"]
    assert (context["profile_id"], context["profile_name"], context["profile_relation"]) == (profile["id"], "作答对象", "朋友")
    path = f"{API}/readings/{item['id']}"
    assert client.put(path + "/personality-profile", headers=owner).status_code == 422
    assert client.delete(f"{API}/me/profiles/{profile['id']}", headers=owner).status_code == 204
    assert create_reading(client, "mbti", source, owner, key).json()["id"] == item["id"]
    assert client.get(path, headers=owner).json()["snapshot"] == item["snapshot"]


def test_personality_owned_history_replay_and_explicit_private_profile_sync(client, monkeypatch):
    from app.readings.personality import BANKS

    owner, other = (session_headers(register_user(client)) for _ in range(2))
    catalog = client.get(f"{API}/personality/catalog").json()
    order = [item["id"] for item in catalog["questions"]]
    payload = {
        "version": catalog["version"], "order": order,
        "answers": {item["id"]: int(item["reverse"]) for item in catalog["questions"]},
    }
    missing = {**payload, "answers": {key: value for key, value in payload["answers"].items() if key != order[0]}}
    assert create_reading(client, "mbti", missing, owner).status_code == 422
    assert create_reading(client, "mbti", {**payload, "order": [order[0], *order[:-1]]}, owner).status_code == 422
    assert create_reading(client, "mbti", {**payload, "order": [*order, order[0]]}, owner).status_code == 422

    profile = {"display_name": "资料仍保留", "details": {"bio": "保留这段文字", "mbti": "INFJ", "public_mbti": True}}
    assert client.put(f"{API}/me", headers=owner, json=profile).status_code == 200
    key = uuid4().hex
    saved = create_reading(client, "mbti", payload, owner, key)
    assert saved.status_code == 200, saved.text
    item = saved.json()
    path = f"{API}/readings/{item['id']}"
    assert item["saved"] and item["result"]["pattern"] == "ESTJ"
    assert item["result"]["review"][0]["prompt"] == catalog["questions"][0]["prompt"]
    assert client.get(f"{API}/auth/session", headers=owner).json()["details"]["mbti"] == "INFJ"
    assert client.get(path, headers=other).status_code == 404
    assert client.put(path + "/personality-profile", headers=other).status_code == 404

    sync = client.put(path + "/personality-profile", headers=owner)
    assert sync.status_code == 200, sync.text
    assert sync.json()["details"]["mbti"] == "ESTJ"
    assert sync.json()["details"]["public_mbti"] is False
    assert sync.json()["details"]["bio"] == "保留这段文字"

    share = client.post(f"{API}/shares", headers=owner, json={"reading_id": item["id"]})
    public = client.get(f"{API}/shares/{share.json()['id']}").text
    assert "ESTJ" not in public and catalog["questions"][0]["prompt"] not in public
    history = client.get(f"{API}/readings/summaries?kind=mbti&saved=true", headers=owner).json()
    assert [row["id"] for row in history["items"]] == [item["id"]]

    mixed = {**payload, "answers": dict(payload["answers"])}
    for index in (1, 2, 3):
        mixed["answers"][f"energy-{index}"] = 1 - mixed["answers"][f"energy-{index}"]
    near = create_reading(client, "mbti", mixed, owner)
    assert near.json()["result"]["pattern"] == "XSTJ"
    unresolved = f"{API}/readings/{near.json()['id']}/personality-profile"
    assert client.put(unresolved, headers=owner).status_code == 422
    assert create_reading(client, "mbti", mixed, owner, key).status_code == 409
    monkeypatch.delitem(BANKS, catalog["version"])
    assert client.get(path, headers=owner).json()["result"] == item["result"]
    assert create_reading(client, "mbti", payload, owner, key).json()["result"] == item["result"]
    assert create_reading(client, "mbti", payload, owner).status_code == 422


def test_private_wishes_keep_real_reference_and_account_permissions(client):
    owner, other = (session_headers(register_user(client)) for _ in range(2))
    wishes = f"{API}/me/wishes"
    times = wishes + "/reference-times"
    local = {"star": "月亮", "day": "2024-04-08", "timezone": "Asia/Shanghai"}
    query = client.get(times, params=local)
    assert query.status_code == 200, query.text
    eclipse = query.json()[0]
    assert eclipse["name"] == "朔（新月）"
    assert eclipse["kind"] == "phase"
    assert eclipse["date"] == "2024-04-09"
    assert eclipse["local"].startswith("2024-04-09T02:20")
    california = client.get(times, params={**local, "timezone": "America/Los_Angeles"}).json()[0]
    assert california["id"] == eclipse["id"]
    assert california["date"] == "2024-04-08"
    assert california["utc"] == eclipse["utc"]
    july = client.get(times, params={**local, "star": "金星", "day": "2024-07-15", "timezone": "America/Los_Angeles"}).json()[0]
    assert july["kind"] == "plan" and july["local"] == "2024-07-15T20:00:00-07:00"
    assert client.get(times, params={
        "star": "金星", "day": "2024-03-10", "timezone": "America/Los_Angeles", "clock": "02:30",
    }).status_code == 422

    path = wishes + "/" + str(uuid4())
    data = {
        "body": "这是一封需要保留隐私的愿望。",
        "theme": "事业", "star": "月亮", "color": "玄夜金",
        "timing": {"day": "2024-04-08", "timezone": "Asia/Shanghai"}, "slot_id": eclipse["id"],
    }
    assert client.post(path, json=data).status_code in (401, 403)
    assert client.post(path, json={**data, "slot_id": "forged"}, headers=owner).status_code == 422
    assert client.post(path, json={**data, "published": True}, headers=owner).status_code == 422
    response = client.post(path, json=data, headers=owner)
    assert response.status_code == 201, response.text
    saved = response.json()
    assert saved["slot"] == eclipse
    assert client.post(path, headers=owner, json=data).json() == saved
    assert client.post(path, headers=owner, json={**data, "body": "完全不同的愿望内容"}).status_code == 409
    assert client.get(wishes, headers=owner).json() == [saved]
    assert client.get(wishes, headers=owner, params={"day": "2024-04-08"}).json() == [saved]
    assert client.get(wishes, headers=owner, params={"day": "2024-04-09"}).json() == []
    assert client.get(wishes, headers=other).json() == []
    assert client.get(path, headers=other).status_code == 404
    assert client.put(path, headers=other, json=data).status_code == 404
    assert client.delete(path, headers=other).status_code == 404

    edit = {**data, "body": "下一步先整理手头的机会。", "visibility_preference": "review_later"}
    revised = client.put(path, headers=owner, json=edit)
    assert revised.status_code == 200, revised.text
    assert revised.json()["slot"] == eclipse
    assert revised.json()["visibility_preference"] == "review_later"
    assert client.get(wishes, headers=other).json() == []
    assert client.delete(path, headers=owner).status_code == 204
    assert client.get(path, headers=owner).status_code == 404
    assert client.put(path, headers=owner, json=edit).status_code == 404


def test_private_prayer_is_once_per_account_and_beijing_day(client, monkeypatch):
    from app.accounts import wishes

    owner, other = (session_headers(register_user(client)) for _ in range(2))
    guest = session_headers(client.post(f"{API}/auth/guest", json={"transport": "bearer"}))
    path = f"{API}/me/wishes/prayer"
    before_midnight = datetime.fromisoformat("2026-12-02T15:59:59+00:00")
    monkeypatch.setattr(wishes, "utc_now", lambda: before_midnight)
    empty = {"day": "2026-12-02", "joined_at": None}

    assert client.get(path).status_code == 401
    assert client.put(path, headers=guest).status_code == 403
    assert client.get(path, headers=owner).json() == empty
    with ThreadPoolExecutor(max_workers=3) as pool:
        responses = list(pool.map(lambda _: client.put(path, headers=owner), range(3)))
    assert all(item.status_code == 200 for item in responses), [item.text for item in responses]
    joined = {"day": "2026-12-02", "joined_at": "2026-12-02T15:59:59Z"}
    assert all(item.json() == joined for item in responses)
    assert client.get(path, headers=other).json() == empty

    monkeypatch.setattr(wishes, "utc_now", lambda: before_midnight + timedelta(microseconds=1))
    assert client.put(path, headers=owner).json() == joined
    monkeypatch.setattr(wishes, "utc_now", lambda: before_midnight + timedelta(seconds=1))
    assert client.get(path, headers=owner).json() == {"day": "2026-12-03", "joined_at": None}
    assert client.put(path, headers=owner).json() == {"day": "2026-12-03", "joined_at": "2026-12-02T16:00:00Z"}


def test_wish_actions_and_progress_are_private_and_preserve_existing_wishes(client):
    from hashlib import sha256

    from app.accounts.models import PrivateWish
    from app.accounts.wishes import WishInput

    owner_login, peer_login = (register_user(client) for _ in range(2))
    owner, peer = (session_headers(user) for user in (owner_login, peer_login))
    owner_id = UUID(owner_login.json()["account"]["id"])
    root = f"{API}/me/wishes"
    wish_id = uuid4()
    path = f"{root}/{wish_id}"
    payload = {"body": "每周都为阅读留一点时间。", "timing": {"day": "2026-12-01"}}
    old_input = WishInput.model_validate(payload)
    async def store_old_wish():
        async with client.app.state.sessions.begin() as db:
            db.add(PrivateWish(account_id=owner_id, id=wish_id,
                creation_hash=sha256(old_input.model_dump_json(exclude={"action", "review_on"}).encode()).hexdigest(),
                details={**old_input.model_dump(mode="json", exclude={"action", "review_on"}), "slot": None}))

    client.portal.call(store_old_wish)
    legacy = client.post(path, headers=owner, json=payload)
    assert legacy.status_code == 201, legacy.text
    assert legacy.json()["progress"] == "not_started" and legacy.json()["action"] == ""
    assert client.put(path, headers=owner, json={**payload, "action": "  读完一篇短文  "}).json()["action"] == "读完一篇短文"
    status = {"progress": "in_progress"}
    assert client.put(path + "/progress", headers=peer, json=status).status_code == 404
    assert client.put(path + "/progress", headers=owner, json={**status, "published": True}).status_code == 422
    changed = client.put(path + "/progress", headers=owner, json=status).json()
    assert changed["progress"] == "in_progress" and changed["action"] == "读完一篇短文"
    assert client.put(path + "/progress", headers=owner, json=status).json() == changed
    revised = client.put(path, headers=owner, json={**payload, "body": "周末留一点时间读书。"}).json()
    assert revised["action"] == "读完一篇短文" and revised["progress"] == "in_progress"
    assert client.get(root, headers=peer).json() == []
    assert client.get(root, headers=owner, params={"day": "2026-12-01"}).json() == [revised]
    assert client.post(f"{API}/shares", headers=owner, json={"reading_id": str(wish_id)}).status_code == 404
    assert client.delete(path, headers=owner).status_code == 204
    assert client.put(path + "/progress", headers=owner, json=status).status_code == 404


def test_community_privacy_follow_feed_and_moderation(client):
    owner_login, visitor_login, reviewer_login = (register_user(client) for _ in range(3))
    owner, visitor, reviewer = (session_headers(response) for response in (owner_login, visitor_login, reviewer_login))
    owner_id, visitor_id, reviewer_id = (response.json()["account"]["id"] for response in (owner_login, visitor_login, reviewer_login))
    base = f"{API}/community"
    owner_url = f"{base}/profiles/{owner_id}"
    assert client.get(owner_url).status_code == 404
    private = client.put(f"{API}/me", headers=owner, json={
        "display_name": "独立保存的姓名", "details": {"birth": "1998-04-13", "bio": "私人账户签名", "public_birthday": True},
    })
    assert private.status_code == 200, private.text
    draft = {
        "enabled": True, "nickname": "夜览人", "show_nickname": True,
        "avatar": "moon", "show_avatar": True, "birthday": "04-13",
        "sign": "aries", "show_sign": True, "personality": "INFP", "bio": "只在编辑器里保留",
    }
    settings = f"{base}/me/profile"
    assert client.put(settings, headers=owner, json={**draft, "birth": "1998-04-13"}).status_code == 422
    assert client.put(settings, headers=owner, json=draft).status_code == 200
    access = client.get(owner_url)
    assert access.status_code == 200, access.text
    assert access.headers["cache-control"] == "private, no-store"
    assert access.json() == {"id": owner_id, "nickname": "夜览人", "avatar": "moon", "sign": "aries",
                             "owner": False, "following": False, "followers_count": 0, "following_count": 0}
    assert client.get(owner_url, headers=owner).json()["owner"]
    assert client.put(settings, headers=visitor, json={"enabled": True}).status_code == 200
    follow = f"{base}/me/relations/{owner_id}/follow"
    assert client.put(follow, headers=visitor).status_code == 204
    assert client.put(follow, headers=visitor).status_code == 204
    assert client.get(owner_url, headers=visitor).json()["followers_count"] == 1
    assert client.get(f"{base}/me/relations?kind=followers", headers=owner).json() == [{"id": visitor_id}]
    assert client.get(f"{base}/me/relations", headers=visitor).json()[0]["id"] == owner_id
    assert client.delete(follow, headers=visitor).status_code == 204
    assert client.get(f"{base}/me/relations", headers=visitor).json() == []
    assert client.put(follow, headers=visitor).status_code == 204

    post = f"{base}/posts/{uuid4()}"
    payload = {"body": "这是一条公开观星动态。"}
    first = client.post(post, headers=owner, json=payload)
    assert first.status_code == 201, first.text
    assert first.json()["status"] == "pending"
    assert client.post(post, headers=owner, json=payload).json()["id"] == first.json()["id"]
    assert client.get(post, headers=visitor).status_code == 404
    client.app.state.settings = client.app.state.settings.model_copy(update={"community_reviewer_ids": (UUID(reviewer_id),)})
    review_url = f"{base}/moderation/publications/post/{first.json()['id']}"
    approval = {"decision": "approve", "expected_updated_at": first.json()["updated_at"]}
    assert client.put(review_url, headers=visitor, json=approval).status_code == 403
    assert client.put(review_url, headers=reviewer, json=approval).json()["status"] == "published"
    assert client.get(f"{base}/posts?scope=following", headers=visitor).json()[0]["body"] == payload["body"]
    assert client.put(post, headers=visitor, json={"body": "未经授权的改动"}).status_code == 404
    assert client.put(post, headers=owner, json={"body": "这一条已编辑。"}).status_code == 204
    assert client.get(post).status_code == 404
    assert client.put(review_url, headers=reviewer, json=approval).status_code == 409
    approval["expected_updated_at"] = client.get(post, headers=owner).json()["updated_at"]
    assert client.put(review_url, headers=reviewer, json=approval).json()["status"] == "published"
    for _ in range(2):
        assert client.put(post + "/reaction", headers=visitor).status_code == 204
    assert client.get(post, headers=visitor).json()["likes"] == 1
    assert client.get(post).json()["body"] == "这一条已编辑。"

    block = f"{base}/me/relations/{visitor_id}/block"
    assert client.put(block, headers=owner).status_code == 204
    assert client.put(block, headers=owner).status_code == 204
    assert client.get(owner_url, headers=visitor).status_code == 404
    assert client.get(post, headers=visitor).status_code == 404
    assert client.get(f"{base}/posts", headers=visitor).json() == []
    assert client.get(f"{base}/me/relations", headers=visitor).json() == []
    assert client.put(follow, headers=visitor).status_code == 404
    assert client.get(f"{base}/me/relations?kind=blocks", headers=owner).json() == [{"id": visitor_id}]
    assert client.delete(block, headers=owner).status_code == 204
    assert client.get(post, headers=visitor).status_code == 200
    assert client.get(owner_url, headers=visitor).json()["following"] is False

    report_url = f"{base}/me/reports"
    abusive = {"target_kind": "post", "target_id": first.json()["id"], "reason": "其他", "details": "请管理员复核。"}
    submitted = client.post(report_url, headers=visitor, json=abusive)
    assert submitted.status_code == 201, submitted.text
    receipt = submitted.json()
    assert receipt["status"] == "received"
    receipt_url = report_url + "/" + receipt["id"]
    assert client.get(receipt_url, headers=visitor).json() == receipt
    assert client.get(receipt_url, headers=owner).status_code == 404
    assert client.post(report_url, headers=visitor, json=abusive).json() == receipt
    assert client.get(report_url, headers=owner).json() == []
    queue = f"{base}/moderation/reports"
    assert client.get(queue, headers=visitor).status_code == 403
    client.app.state.settings = client.app.state.settings.model_copy(update={"community_reviewer_ids": (UUID(reviewer_id),)})
    review_result = client.get(queue, headers=reviewer)
    assert review_result.status_code == 200, review_result.text
    review_row = next(row for row in review_result.json() if row["id"] == receipt["id"])
    assert review_row["evidence"]["body"] == "这一条已编辑。"
    review = f"{queue}/{receipt['id']}"
    assert client.get(review, headers=visitor).status_code == 403
    assert client.get(queue, params={"include_evidence": False, "target_kind": "post"}, headers=reviewer).json()[0]["evidence"] == {}
    assert client.put(review, headers=reviewer, json={"action": "review", "reason": "正在核对原动态"}).json()["status"] == "reviewing"
    hide = {"action": "hide", "reason": "已核对公开动态"}
    assert client.put(review, headers=reviewer, json=hide).json()["status"] == "resolved"
    assert client.put(review, headers=reviewer, json=hide).status_code == 200
    history = client.get(review, headers=reviewer).json()["review_log"]
    assert [row["reason"] for row in history] == ["正在核对原动态", "已核对公开动态"]
    assert [row["operator_id"] for row in history] == [reviewer_id, reviewer_id]
    assert "review_log" not in client.get(receipt_url, headers=visitor).json()
    assert client.get(post).status_code == 404
    assert client.get(post, headers=owner).json()["status"] == "removed"
    assert client.get(report_url, headers=visitor).json()[0]["status"] == "resolved"

    second = f"{base}/posts/{uuid4()}"
    second_post = client.post(second, headers=owner, json=payload)
    assert second_post.status_code == 201
    assert client.put(f"{base}/moderation/publications/post/{second_post.json()['id']}", headers=reviewer, json={
        "decision": "approve", "expected_updated_at": second_post.json()["updated_at"],
    }).status_code == 200
    second_receipt = client.post(report_url, headers=visitor, json={**abusive, "target_id": second_post.json()["id"]}).json()
    assert client.delete(second, headers=owner).status_code == 204
    assert client.get(second).status_code == 404
    assert client.get(second, headers=owner).json()["status"] == "withdrawn"
    second_review = queue + "/" + second_receipt["id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda action: client.put(second_review, headers=reviewer, json={"action": action}), ("hide", "dismiss")))
    assert sorted(item.status_code for item in outcomes) == [200, 409]
    assert len(client.get(second_review, headers=reviewer).json()["review_log"]) == 1
    assert client.get(report_url + "/" + second_receipt["id"], headers=visitor).status_code == 200
    assert client.put(settings, headers=owner, json={**draft, "show_birthday": True, "show_nickname": False}).status_code == 200
    after = client.get(owner_url).json()
    assert after["birthday"] == "04-13" and "nickname" not in after
    assert client.put(settings, headers=owner, json={**draft, "enabled": False}).status_code == 200
    assert client.get(owner_url).status_code == 404


def test_real_chat_retry_pagination_cross_device_reads_and_access(client):
    sender_ticket, receiver_ticket, outsider_ticket = (register_user(client) for _ in range(3))
    sender, receiver, outsider = map(session_headers, (sender_ticket, receiver_ticket, outsider_ticket))
    username = receiver_ticket.json()["account"]["username"]
    receiver_id = receiver_ticket.json()["account"]["id"]
    root = f"{API}/social"
    created = client.post(root + "/rooms", json={"username": username}, headers=sender)
    assert created.status_code == 200, created.text
    room_id = created.json()["id"]
    room = root + "/rooms/" + room_id
    message = {"client_id": str(uuid4()), "text": "联调测试第一条"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: client.post(room + "/messages", json=message, headers=sender), range(2)))
    for response in responses:
        assert response.status_code == 200, response.text
    assert responses[0].json()["id"] == responses[1].json()["id"]
    assert responses[0].json()["sequence"] == 1
    conflict = client.post(room + "/messages", json={**message, "text": "另一条"}, headers=sender)
    assert conflict.status_code == 409
    for index in range(2, 6):
        entry = client.post(room + "/messages", json={"text": f"第 {index} 条", "client_id": str(uuid4())}, headers=sender)
        assert entry.status_code == 200, entry.text

    newest = client.get(room + "/messages?limit=2", headers=receiver).json()
    assert [item["sequence"] for item in newest["items"]] == [4, 5] and newest["more"]
    earlier = client.get(room + "/messages?before=4&limit=2", headers=receiver).json()
    assert [item["sequence"] for item in earlier["items"]] == [2, 3]
    assert [item["sequence"] for item in client.get(room + "/messages?after=3", headers=receiver).json()["items"]] == [4, 5]
    assert client.get(room + "/messages", headers=outsider).status_code == 404
    assert client.post(room + "/messages", json=message, headers=outsider).status_code == 404

    assert client.get(root + "/inbox", headers=receiver).json()["unread"]["chat"] == 1
    browser2 = client.post(f"{API}/auth/login", json={
        "identifier": username, "password": PASSWORD, "transport": "bearer",
    })
    assert browser2.status_code == 200, browser2.text
    second = session_headers(browser2)
    assert client.put(room + "/read", json={"through": 5}, headers=second).json()["through"] == 5
    assert client.put(room + "/read", json={"through": 2}, headers=receiver).json()["through"] == 5
    assert client.get(root + "/rooms?unread=true", headers=receiver).json()["items"] == []
    assert client.put(room + "/read", json={"through": 6}, headers=receiver).status_code == 422
    assert client.get(root + "/rooms", headers=receiver).json()["items"][0]["id"] == room_id

    report_body = {"message_id": responses[0].json()["id"], "reason": "spam"}
    assert client.post(room + "/reports", json=report_body, headers=sender).status_code == 404
    report = client.post(room + "/reports", json=report_body, headers=receiver)
    assert report.status_code == 200 and report.json()["status"] == "received"
    assert client.post(room + "/reports", json=report_body, headers=receiver).json() == report.json()

    assert client.put(root + "/blocks/" + receiver_id, headers=sender).status_code == 200
    assert client.get(room, headers=receiver).json()["can_send"] is False
    rejected = client.post(room + "/messages", json={"text": "应拒绝", "client_id": str(uuid4())}, headers=receiver)
    assert rejected.status_code == 403
    assert client.post(root + "/rooms", json={"username": username}, headers=sender).status_code == 403
    assert client.delete(root + "/blocks/" + receiver_id, headers=sender).status_code == 204
    assert client.get(room, headers=receiver).json()["can_send"] is True


def test_chat_card_permissions_and_inbox_notice_sources(client):
    a, b, c = (register_user(client) for _ in range(3))
    owner, peer, stranger = map(session_headers, (a,b,c))
    first, second = a.json()["account"]["id"], b.json()["account"]["id"]
    root = f"{API}/social"
    room_info = client.post(root + "/rooms", json={"peer_id": second}, headers=owner)
    assert room_info.status_code == 200, room_info.text
    room = root + "/rooms/" + room_info.json()["id"]
    reading = create_reading(client, "astro", {"birth": BIRTH, "latitude": 31.2, "longitude": 121.5}, owner).json()
    card_share = client.post(f"{API}/shares", json={"reading_id": reading["id"]}, headers=owner).json()
    attached = {"client_id": str(uuid4()), "share_id": card_share["id"]}
    assert client.post(room + "/messages", json=attached, headers=peer).status_code == 404
    assert client.post(room + "/messages", json=attached, headers=stranger).status_code == 404
    sent = client.post(room + "/messages", json=attached, headers=owner)
    assert sent.status_code == 200, sent.text
    reported = client.post(room + "/reports", headers=peer, json={"message_id": sent.json()["id"], "reason": "spam"})
    assert reported.status_code == 200, reported.text
    receipt = f"{API}/community/me/reports/{reported.json()['id']}"
    assert client.get(receipt, headers=peer).json()["target_kind"] == "chat"
    assert client.get(receipt, headers=owner).status_code == 404
    assert client.get(receipt, headers=stranger).status_code == 404
    card_endpoint = room + "/messages/" + sent.json()["id"] + "/card"
    public_card = client.get(card_endpoint, headers=peer)
    assert public_card.status_code == 200
    assert set(public_card.json()) == {"title", "summary", "expires_at"}
    assert "121.5" not in public_card.text and "2022" not in public_card.text
    assert client.get(card_endpoint, headers=stranger).status_code == 404
    assert client.delete(f"{API}/shares/{card_share['id']}", headers=owner).status_code == 204
    assert client.get(card_endpoint, headers=peer).status_code == 404
    assert client.get(room + "/messages", headers=peer).json()["items"][0]["card"] == {"available": False}
    assert client.post(room + "/messages", json=attached, headers=owner).json()["id"] == sent.json()["id"]

    activity = str(uuid4())
    event_url = f"{API}/me/events/{activity}"
    event = {"title": "私人活动测试", "date": "2026-12-02", "reminder": True}
    assert client.put(event_url, json=event, headers=peer).status_code == 200
    notices = client.get(root + "/notices?category=activity", headers=peer).json()["items"]
    assert len(notices) == 1 and notices[0]["unread"] and notices[0]["target_id"] == activity
    assert client.get(root + "/notices?category=activity", headers=owner).json()["items"] == []
    notice_uri = root + "/notices/" + notices[0]["id"] + "/read"
    client.put(notice_uri, headers=owner)
    assert client.get(root + "/notices?category=activity&unread=true", headers=peer).json()["items"]
    assert client.put(root + "/notification-settings", json={"enabled": False}, headers=peer).status_code == 200
    assert client.put(f"{API}/me", json={"display_name": "测试偏好", "details": {}}, headers=peer).status_code == 200
    stats = client.get(root + "/inbox", headers=peer).json()
    assert not stats["enabled"] and stats["unread"]["activity"] == 1
    assert client.put(notice_uri, headers=peer).status_code == 204
    assert client.get(root + "/notices?category=activity&unread=true", headers=peer).json()["items"] == []

    for header in (owner, peer):
        response = client.put(f"{API}/community/me/profile", json={"enabled": True}, headers=header)
        assert response.status_code == 200, response.text
    assert client.put(f"{API}/community/me/relations/{second}/follow", headers=owner).status_code == 204
    follow = client.get(root + "/notices?category=interaction", headers=peer).json()["items"]
    assert follow[0]["target_id"] == first
    profile = client.post(f"{API}/me/profiles", json={"name": "邀请档案", "birth": BIRTH}, headers=owner).json()
    pair = {"recipient_id": second, "profile_id": profile["id"], "purpose": "联调邀请"}
    invite = client.post(f"{API}/pair-invitations", json=pair, headers={**owner, "Idempotency-Key": uuid4().hex})
    assert invite.status_code in (200, 201), invite.text
    assert client.get(root + "/notices?category=invitation", headers=peer).json()["items"][0]["target_id"] == invite.json()["id"]
    assert client.put(root + "/blocks/" + first, headers=peer).status_code == 200
    assert client.get(root + "/notices?category=interaction", headers=peer).json()["items"] == []
    assert client.get(root + "/notices?category=invitation", headers=peer).json()["items"] == []
    refused = client.post(f"{API}/pair-invitations", json=pair, headers={**owner, "Idempotency-Key": uuid4().hex})
    assert refused.status_code in (403, 404)


def test_matching_uses_public_opt_in_and_revokes_contact_on_pause_withdraw_or_block(client):
    owner_login, peer_login, hidden_login = (register_user(client) for _ in range(3))
    owner, peer, outsider = (session_headers(result) for result in (owner_login, peer_login, hidden_login))
    owner_id, peer_id, outsider_id = (result.json()["account"]["id"] for result in (owner_login, peer_login, hidden_login))
    root = f"{API}/matching"
    assert client.get(f"{root}/status").json() == {"available": True}
    disabled = client.app.state.settings.model_copy(update={"community_matching_enabled": False})
    with TestClient(create_app(disabled)) as paused:
        response = paused.get(f"{root}/status")
        assert response.json() == {"available": False}
        assert response.headers["Cache-Control"] == "no-store"
    profile = f"{API}/community/me/profile"
    rooms = f"{API}/social/rooms"
    preference = {"enabled": True, "birthday_enabled": True, "preferred_sign": "pisces"}
    assert client.get(f"{root}/candidates?mode=birthday").status_code == 401
    guest = session_headers(client.post(f"{API}/auth/guest", json={"transport": "bearer"}))
    assert client.get(f"{root}/candidates?mode=birthday", headers=guest).status_code == 403
    assert client.put(f"{root}/preferences", headers=owner, json=preference).status_code == 409
    personal = {"enabled": True, "birthday": "02-29", "show_birthday": True, "sign": "pisces",
                "show_sign": True, "nickname": "私下保存的昵称"}
    for user in (owner, peer):
        assert client.put(profile, headers=user, json=personal).status_code == 200
    assert client.put(profile, headers=outsider, json={**personal, "show_birthday": False, "show_sign": False}).status_code == 200
    assert client.put(f"{root}/preferences", headers=outsider, json=preference).status_code == 422
    assert client.put(f"{root}/preferences", headers=owner, json=preference).status_code == 200
    assert client.get(f"{root}/candidates?mode=birthday", headers=owner).json() == []
    assert client.put(f"{root}/preferences", headers=peer, json=preference).status_code == 200
    assert client.put(f"{root}/preferences", headers=outsider, json={"enabled": True}).status_code == 200
    birthday = client.get(f"{root}/candidates?mode=birthday", headers=owner)
    assert birthday.status_code == 200, birthday.text
    assert birthday.json() == [{
        "profile": {"id": peer_id, "birthday": "02-29", "sign": "pisces"},
        "reason": "公开生日月日相同", "mutual": False,
    }]
    assert client.put(profile, headers=peer, json={**personal, "show_birthday": False}).status_code == 200
    assert client.get(f"{root}/candidates?mode=birthday", headers=owner).json() == []
    assert client.get(f"{root}/candidates?mode=birthday", headers=peer).status_code == 409
    assert client.put(profile, headers=peer, json={**personal, "birthday": "02-28"}).status_code == 200
    assert client.get(f"{root}/candidates?mode=birthday", headers=owner).json() == []
    assert client.put(profile, headers=peer, json=personal).status_code == 200
    assert client.get(f"{root}/candidates", headers=owner).json()[0]["profile"]["id"] == peer_id
    assert client.get(f"{root}/candidates?offset=1&limit=1", headers=owner).json() == []

    assert client.post(rooms, headers=owner, json={"peer_id": peer_id}).status_code == 403
    assert client.post(rooms, headers=owner, json={"username": peer_login.json()["account"]["username"]}).status_code == 403
    first = f"{root}/choices/{peer_id}"
    second = f"{root}/choices/{owner_id}"
    with ThreadPoolExecutor(max_workers=2) as pool:
        submitted = list(pool.map(lambda values: client.put(values[0], headers=values[1], json={
            "action": "like", "mode": "birthday",
        }), ((first, owner), (second, peer))))
    assert all(row.status_code == 200 for row in submitted), [row.text for row in submitted]
    assert any(row.json()["mutual"] for row in submitted)
    assert client.get(f"{root}/candidates?mode=birthday", headers=owner).json() == []
    matched = client.get(f"{root}/choices", headers=owner)
    assert matched.json()[0]["mutual"], matched.text
    assert client.put(first, headers=owner, json={"action": "like", "mode": "birthday"}).json()["mutual"]
    opened = client.post(rooms, headers=owner, json={"peer_id": peer_id})
    assert opened.status_code == 200, opened.text
    room = f"{rooms}/{opened.json()['id']}"
    assert client.post(rooms, headers=peer, json={"peer_id": owner_id}).json()["id"] == opened.json()["id"]
    assert client.get(room, headers=outsider).status_code == 404
    assert client.post(room + "/messages", headers=owner, json={"client_id": str(uuid4()), "text": "可以聊聊星象。"}).status_code == 200
    assert client.get(rooms, headers=owner).json()["items"][0]["can_send"] is True

    assert client.put(f"{root}/preferences", headers=peer, json={**preference, "enabled": False}).status_code == 200
    assert client.get(room, headers=owner).json()["can_send"] is False
    assert client.get(rooms, headers=owner).json()["items"][0]["can_send"] is False
    assert client.post(room + "/messages", headers=owner, json={"client_id": str(uuid4()), "text": "暂停后应被拒绝的消息"}).status_code == 403
    assert client.put(f"{root}/preferences", headers=peer, json=preference).status_code == 200
    assert client.get(room, headers=owner).json()["can_send"] is True
    assert client.put(first, headers=owner, json={"action": "withdraw"}).json()["mutual"] is False
    assert client.get(room, headers=peer).json()["can_send"] is False
    assert client.put(first, headers=owner, json={"action": "like","mode":"birthday"}).json()["mutual"]

    block = f"{API}/community/me/relations/{peer_id}/block"
    assert client.put(block, headers=owner).status_code == 204
    assert client.get(f"{root}/candidates?mode=birthday", headers=peer).json() == []
    assert client.get(room, headers=owner).json()["can_send"] is False
    assert client.delete(block, headers=owner).status_code == 204
    assert client.get(room, headers=owner).json()["can_send"] is False
    assert client.get(f"{root}/choices", headers=owner).json() == []
    assert client.put(first, headers=owner, json={"action":"skip","mode":"birthday"}).json()["state"] == "skipped"
    assert client.get(f"{root}/candidates?mode=birthday", headers=owner).json() == []

    client.app.state.settings = client.app.state.settings.model_copy(update={"community_matching_enabled": False})
    assert client.get(f"{root}/preferences", headers=owner).json()["available"] is False
    assert client.get(f"{root}/candidates", headers=owner).status_code == 503


def test_matching_exit_needs_fresh_mutual_consent_and_rechecks_old_addresses(client):
    a, b = (register_user(client) for _ in range(2))
    first, second = (item.json()["account"]["id"] for item in (a, b))
    sender, receiver = map(session_headers, (a, b))
    root = f"{API}/matching"
    profile = f"{API}/community/me/profile"
    for user in (sender, receiver):
        assert client.put(profile, headers=user, json={"enabled": True}).status_code == 200
    assert client.put(root + "/preferences", headers=sender, json={"enabled": True}).status_code == 200
    assert client.get(root + "/candidates/" + second, headers=sender).status_code == 404
    rooms = f"{API}/social/rooms"
    assert client.post(rooms, headers=sender, json={"peer_id": second}).status_code == 403
    assert client.post(rooms, headers=receiver, json={"peer_id": first}).status_code == 403
    assert client.put(root + "/preferences", headers=receiver, json={"enabled": True}).status_code == 200
    assert client.get(root + "/candidates/" + second, headers=sender).status_code == 200

    own = root + "/choices/" + second
    other = root + "/choices/" + first
    assert client.put(own, headers=sender, json={"action": "like"}).json()["mutual"] is False
    assert client.put(other, headers=receiver, json={"action": "like"}).json()["mutual"] is True
    assert client.get(root + "/candidates/" + second + "?saved=true", headers=sender).json()["mutual"]
    opened = client.post(rooms, headers=sender, json={"peer_id": second, "via": "matching"}).json()
    address = rooms + "/" + opened["id"]
    assert opened["can_send"]
    assert client.delete(root + "/preferences", headers=receiver).json()["enabled"] is False
    assert client.get(root + "/candidates/" + first + "?saved=true", headers=receiver).status_code == 409
    assert client.get(root + "/candidates/" + second + "?saved=true", headers=sender).status_code == 404
    assert client.get(f"{API}/community/profiles/{second}", headers=sender).status_code == 200
    for user in (sender, receiver):
        assert client.get(address, headers=user).json()["can_send"] is False
    assert client.put(root + "/preferences", headers=receiver, json={"enabled": True}).status_code == 200
    assert client.get(address, headers=sender).json()["can_send"] is False
    assert client.put(other, headers=receiver, json={"action": "like"}).json()["mutual"] is False
    assert client.put(own, headers=sender, json={"action": "like"}).json()["mutual"] is True
    assert client.get(address, headers=sender).json()["can_send"] is True


def test_follow_notice_context_and_mutual_list_hide_blocked_users(client):
    a, b = (register_user(client) for _ in range(2))
    first, second = (item.json()["account"]["id"] for item in (a, b))
    actor, viewer = map(session_headers, (a, b))
    relation = f"{API}/community/me/relations"
    for user in (actor, viewer):
        assert client.put(f"{API}/community/me/profile", headers=user,
                          json={"enabled": True, "nickname": "公开星友", "show_nickname": True}).status_code == 200
    assert client.put(f"{relation}/{second}/follow", headers=actor).status_code == 204
    notices = f"{API}/social/notices?category=interaction&interaction_kind=follow&include_context=true"
    item = client.get(notices, headers=viewer).json()["items"][0]
    assert item["actor"]["id"] == first and item["target_available"] and not item["following"]
    assert client.get(notices.replace("interaction_kind=follow", "interaction_kind=post"), headers=viewer).json()["items"] == []
    assert client.put(f"{relation}/{first}/follow", headers=viewer).status_code == 204
    assert client.get(f"{notices}&anchor={item['id']}", headers=viewer).json()["items"][0]["following"]
    mutual = client.get(f"{relation}?kind=mutual&anchor={first}", headers=viewer).json()
    assert [row["id"] for row in mutual] == [first]
    assert client.put(f"{relation}/{first}/block", headers=viewer).status_code == 204
    assert client.get(notices, headers=viewer).json()["items"] == []
    assert client.get(f"{relation}?kind=mutual", headers=viewer).json() == []


def test_benefits_checkin_trial_invite_and_beijing_day(client, monkeypatch):
    from datetime import UTC

    from app.benefits import rewards
    from app.benefits import router as benefits

    owner_from = register_user(client)
    owner = session_headers(owner_from)
    other = session_headers(register_user(client))
    home = f"{API}/me/benefits"
    time = datetime(2026, 11, 30, 15, 59, tzinfo=UTC)
    monkeypatch.setattr(benefits, "utc_now", lambda: time)
    monkeypatch.setattr(rewards, "utc_now", lambda: time)
    empty = client.get(home, headers=owner).json()
    assert empty["balance"] == 0 and empty["day"] == "2026-11-30"
    assert empty["reset_at"].startswith("2026-12-01T00:00:00+08:00")
    assert empty["quotas"]["ai"]["remaining"] == 8
    assert empty["quota_states"] == {"ai": "available", "report": "available", "deep": "available"}
    assert empty["trial"]["status"] == "unused" and not empty["payment_enabled"]
    assert client.get(home, headers={}).status_code == 401
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda _: client.post(home + "/check-in", headers=owner), range(4)))
    assert all(item.status_code == 200 and item.json()["balance"] == 3 for item in responses)
    assert len(client.get(home + "/stars", headers=owner).json()) == 1
    assert client.get(home + "/stars", headers=other).json() == []
    time += timedelta(minutes=2)
    changed = client.get(home, headers=owner).json()
    assert changed["day"] == "2026-12-01" and not changed["checkin"]["completed"]
    assert client.post(home + "/check-in", headers=owner).json()["balance"] == 6

    trial = client.post(home + "/trial", headers=owner).json()
    assert trial["trial"]["status"] == "active"
    assert trial["quotas"]["ai"]["remaining"] == 12 and trial["quotas"]["report"]["remaining"] == 5
    assert client.post(home + "/trial", headers=owner).json()["trial"] == trial["trial"]
    time += timedelta(days=7)
    expired = client.post(home + "/trial", headers=owner).json()
    assert expired["trial"]["status"] == "expired" and expired["trial"]["expires_at"] == trial["trial"]["expires_at"]
    assert expired["quotas"]["report"]["remaining"] == 3

    result = client.post(home + "/invite-code", headers=owner)
    assert result.status_code == 200, result.text
    code = result.json()["referral"]["code"]
    assert len(code) == 12 and client.post(home + "/invite-code", headers=owner).json()["referral"]["code"] == code
    registration = f"{API}/auth/register"
    invited = {"username": "i" + uuid4().hex[:16], "password": PASSWORD, "transport": "bearer", "invite_code": code}
    assert client.post(registration, headers=owner, json=invited).status_code == 409
    assert client.post(registration, json={**invited, "invite_code": "000000000000"}).status_code == 422
    assert client.get(home, headers=owner).json()["balance"] == 6
    registered = client.post(registration, json={**invited, "invite_code": code.lower()})
    assert registered.status_code == 201, registered.text
    assert registered.json()["invitation"] == "credited"
    assert client.post(registration, json=invited).status_code == 409
    assert client.get(home, headers=owner).json()["balance"] == 11
    assert client.get(home, headers=owner).json()["referral"]["credited_count"] == 1
    assert client.get(home, headers=session_headers(registered)).json()["balance"] == 0
    assert client.get(home + "/stars", headers=owner).json()[0]["reason"] == "好友完成新账号注册"

    async def exchange(*_):
        return "wx-benefit-test-open-id"

    monkeypatch.setattr("app.accounts.wechat.exchange_code", exchange)
    first_wechat = client.post(f"{API}/auth/wechat", json={"code": "test-code-12345", "invite_code": code})
    assert first_wechat.status_code == 200, first_wechat.text
    assert first_wechat.json()["invitation"] == "credited"
    duplicate = client.post(f"{API}/auth/wechat", json={"code": "test-code-22345", "invite_code": code})
    assert duplicate.json()["invitation"] == "existing"
    assert client.get(home, headers=owner).json()["balance"] == 16

    client.app.state.settings = client.app.state.settings.model_copy(update={
        "star_checkin_enabled": False, "star_invite_enabled": False, "benefit_trial_enabled": False,
    })
    assert client.post(home + "/check-in", headers=owner).status_code == 409
    assert client.post(home + "/invite-code", headers=owner).status_code == 409
    assert client.post(home + "/trial", headers=other).status_code == 409
    inactive = client.post(registration, json={**invited, "username": "i" + uuid4().hex[:16]})
    assert inactive.status_code == 201 and inactive.json()["invitation"] == "inactive"
    assert client.get(home, headers=owner).json()["balance"] == 16


def test_report_quota_serializes_and_replays_without_duplicate_usage(client, monkeypatch):
    from datetime import UTC

    from app.benefits import quota
    from app.benefits import router as benefits
    from app.readings import reports

    owner, other = (session_headers(register_user(client)) for _ in range(2))
    reading = create_reading(client, "tarot", {}, owner).json()
    requests = {"reading_id": reading["id"], "template": "tarot"}
    home, route = f"{API}/me/benefits", f"{API}/reports"
    now = datetime(2026, 11, 30, 15, 59, tzinfo=UTC)
    monkeypatch.setattr(benefits, "utc_now", lambda: now)
    monkeypatch.setattr(quota, "utc_now", lambda: now)
    monkeypatch.setattr(reports, "utc_now", lambda: now)
    assert client.get(route + "/templates/tarot/example").status_code == 200
    bad = client.post(route, json={**requests, "template": "bazi"},
                      headers={**owner, "Idempotency-Key": uuid4().hex})
    assert bad.status_code == 422
    assert client.get(home, headers=owner).json()["quotas"]["report"]["used"] == 0
    keys = [uuid4().hex for _ in range(5)]

    def compose(key, headers=owner):
        return client.post(route, json=requests, headers={**headers, "Idempotency-Key": key})

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(compose, keys))
    delivered = [(key, result.json()) for key, result in zip(keys, results, strict=True) if result.status_code == 200]
    rejected = [(key, result) for key, result in zip(keys, results, strict=True) if result.status_code != 200]
    assert len(delivered) == 3, [r.text for r in results]
    assert all(r.status_code == 429 and r.json()["error"]["code"] == "quota_exhausted" for _, r in rejected)
    key, report = delivered[0]
    assert compose(key).json()["id"] == report["id"]
    assert compose(key, other).status_code == 404
    assert client.delete(route + "/" + report["id"], headers=owner).status_code == 204
    assert compose(key).status_code == 410
    audit = client.get(home + "/usage?kind=report", headers=owner).json()
    assert len(audit) == 3 and {row["state"] for row in audit} == {"consumed"}
    assert {row["result"]["id"] for row in audit if row["result"]} == {value["id"] for _, value in delivered[1:]}
    assert all(row["result"]["view"] == "report" for row in audit if row["result"])
    assert client.get(home + "/usage", headers=other).json() == []
    assert client.get(home, headers=owner).json()["quotas"]["report"] == {
        "used": 3, "remaining": 0, "pending": 0, "limit": 3,
    }
    assert client.get(home, headers=owner).json()["quota_states"]["report"] == "exhausted"
    assert datetime.fromisoformat(audit[0]["updated_at"]).astimezone(UTC).tzinfo == UTC
    assert {row["day"] for row in audit} == {"2026-11-30"}
    now += timedelta(minutes=2)
    assert client.get(home, headers=owner).json()["quotas"]["report"]["remaining"] == 3
    another_key = delivered[1][0]
    assert compose(another_key).json()["id"] == delivered[1][1]["id"]
    assert client.get(home, headers=owner).json()["quotas"]["report"]["remaining"] == 3
    assert compose(rejected[0][0]).status_code == 200
    assert client.get(home, headers=owner).json()["quotas"]["report"]["remaining"] == 2


def test_saved_report_reservation_releases_then_reuses_same_version(client, monkeypatch):
    from threading import Event

    from app.readings import reports

    owner = session_headers(register_user(client))
    source = create_reading(client, "tarot", {}, owner).json()["id"]
    route, home = f"{API}/reports", f"{API}/me/benefits"
    payload = {"reading_id": source, "template": "tarot", "template_version": reports.VERSION, "reuse_existing": True}
    headers = {**owner, "Idempotency-Key": uuid4().hex}
    client.put(f"{API}/readings/{source}", json={"saved": False}, headers=owner).raise_for_status()
    response = client.post(route, json=payload, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "report_source_unsaved"
    client.put(f"{API}/readings/{source}", json={"saved": True}, headers=owner).raise_for_status()

    running, finish = Event(), Event()
    normal = reports.render_report

    def interrupted(template, reading):
        running.set()
        if finish.wait(5):
            raise RuntimeError("controlled renderer failure")
        raise TimeoutError("acceptance wait expired")

    monkeypatch.setattr(reports, "render_report", interrupted)
    with ThreadPoolExecutor(max_workers=1) as pool:
        request = pool.submit(client.post, route, json=payload, headers=headers)
        try:
            assert running.wait(5)
            assert client.get(home, headers=owner).json()["quotas"]["report"] == {
                "used": 0, "remaining": 2, "pending": 1, "limit": 3,
            }
            assert client.post(route, json=payload, headers=headers).json()["error"]["code"] == "quota_in_progress"
        finally:
            finish.set()
        response = request.result(timeout=8)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "report_generation_failed"
    assert client.get(home, headers=owner).json()["quotas"]["report"]["remaining"] == 3
    assert client.get(home + "/usage?kind=report", headers=owner).json()[0]["state"] == "released"

    monkeypatch.setattr(reports, "render_report", normal)
    delivered = client.post(route, json=payload, headers=headers)
    assert delivered.status_code == 200
    assert client.post(route, json=payload, headers=headers).json()["id"] == delivered.json()["id"]
    other_key = {**owner, "Idempotency-Key": uuid4().hex}
    assert client.post(route, json=payload, headers=other_key).json()["id"] == delivered.json()["id"]
    assert client.get(route + "/matching", params={"template": "tarot", "reading_id": source}, headers=owner).json() == [delivered.json()]
    assert client.get(home, headers=owner).json()["quotas"]["report"]["used"] == 1


def test_report_participation_and_feedback_are_scoped_to_the_template_version(client, monkeypatch):
    from app.readings import reports

    owner, other, excluded = (register_user(client) for _ in range(3))
    excluded_id = UUID(excluded.json()["account"]["id"])
    state = client.app.state
    state.settings = state.settings.model_copy(update={
        "participation_min_accounts": 2, "participation_excluded_account_ids": (excluded_id,),
    })
    prefix = uuid4().hex[:10]
    v1, v2 = prefix + "-v1", prefix + "-v2"
    monkeypatch.setattr(reports, "VERSION", v1)
    root = f"{API}/reports"

    def generate(headers, source, key=None):
        return client.post(root, json={"reading_id": source, "template": "tarot"},
                           headers={**headers, "Idempotency-Key": key or uuid4().hex})

    def feedback(report_id):
        return f"{root}/{report_id}/feedback"

    a, b, hidden = (session_headers(user) for user in (owner, other, excluded))
    sources = [create_reading(client, "tarot", {}, headers).json()["id"] for headers in (a, b, hidden)]
    key = uuid4().hex
    first = generate(a, sources[0], key).json()["id"]
    second = generate(a, sources[0]).json()["id"]
    assert generate(a, sources[0], key).json()["id"] == first
    assert generate(a, str(uuid4())).status_code == 404
    skipped = generate(hidden, sources[2]).json()["id"]
    assert client.put(feedback(skipped), headers=hidden, json={"helpful": True}).status_code == 200
    assert client.get(root + "/participation").json() == {"version": v1, "generated": {}, "feedback": {}}

    third = generate(b, sources[1]).json()["id"]
    assert client.get(feedback(first)).status_code == 401
    assert client.get(feedback(first), headers=b).status_code == 404
    assert client.put(feedback(first), headers=b, json={"helpful": True}).status_code == 404
    assert client.get(feedback(first), headers=a).json() is None
    for report_id, headers, helpful in ((first, a, True), (second, a, False), (second, a, False), (third, b, True)):
        vote = client.put(feedback(report_id), headers=headers, json={"helpful": helpful})
        assert vote.status_code == 200 and vote.json() == {"helpful": helpful}
    assert client.get(feedback(first), headers=a).json() == {"helpful": False}
    assert client.get(root + "/participation").json() == {
        "version": v1, "generated": {"tarot": 3}, "feedback": {"tarot": {"respondents": 2, "helpful": 1}},
    }

    monkeypatch.setattr(reports, "VERSION", v2)
    new = generate(a, sources[0]).json()["id"]
    assert client.get(feedback(new), headers=a).json() is None
    assert client.put(feedback(new), headers=a, json={"helpful": True}).status_code == 200
    assert client.get(feedback(first), headers=a).json() == {"helpful": False}
    assert client.get(root + "/participation").json() == {"version": v2, "generated": {}, "feedback": {}}
    monkeypatch.setattr(reports, "VERSION", v1)
    assert client.delete(f"{root}/{second}", headers=a).status_code == 204
    assert client.get(root + "/participation").json() == {
        "version": v1, "generated": {"tarot": 2}, "feedback": {},
    }


def test_official_role_participation_counts_successful_accounts(client, monkeypatch):
    from app.agent.schemas import Reply

    excluded = existing_account_ids(client)
    state = client.app.state
    state.settings = state.settings.model_copy(update={
        "participation_min_accounts": 2, "participation_excluded_account_ids": excluded, "ai_model": "isolated-model",
    })
    state.agent = object()

    async def answer(_state, context):
        if context.question == "本次失败":
            raise TimeoutError()
        return Reply(text="这是测试应答。", needs_input=context.question == "需要补充"), {}

    monkeypatch.setattr("app.agent.router.run_model", answer)
    first, second = (session_headers(register_user(client)) for _ in range(2))
    root = f"{API}/ai/conversations"
    counters = f"{API}/ai/roles/participation"
    a, b = (client.post(root, headers=headers, json={"role": "tarot"}).json()["id"] for headers in (first, second))

    def send(conversation, headers, question, message_id=None):
        submission = client.post(f"{root}/{conversation}/turns", headers=headers, json={
            "client_message_id": message_id or str(uuid4()), "text": question,
        })
        return event_payloads(submission)[-1]["status"]

    message = str(uuid4())
    assert send(a, first, "第一个问题", message) == send(a, first, "第一个问题", message) == "complete"
    assert send(a, first, "第二个问题") == "complete"
    assert send(b, second, "本次失败") == "failed"
    assert send(b, second, "需要补充") == "complete"
    assert client.get(counters).json() == {}
    assert send(b, second, "真正回答") == "complete"
    assert client.get(counters).json() == {"tarot": 2}


def test_ai_quota_stop_failure_retry_and_inflight_account_limit(client, monkeypatch):
    import asyncio
    from threading import Event

    from app.agent.schemas import Reply

    owner = session_headers(register_user(client))
    home, root = f"{API}/me/benefits", f"{API}/ai/conversations"
    conversations = [client.post(root, headers=owner, json={"role": "tarot"}).json()["id"] for _ in range(2)]
    first, second = (f"{root}/{item}/turns" for item in conversations)
    stop_ready = Event()
    fail = True

    async def model(state, context):
        nonlocal fail
        if context.question == "等我停止":
            stop_ready.set()
            await asyncio.Event().wait()
        if context.question == "本轮失败后重试" and fail:
            fail = False
            raise TimeoutError()
        return Reply(text="已完成，供你参考。"), {}

    client.app.state.agent = object()
    monkeypatch.setattr("app.agent.router.run_model", model)

    def submit(path, question, *, message=None, retry=False):
        return client.post(path, headers=owner, json={
            "client_message_id": message or str(uuid4()), "text": question, "retry": retry,
        })

    message = str(uuid4())
    result = event_payloads(submit(first, "本轮失败后重试", message=message))[-1]
    assert result["status"] == "failed"
    assert client.get(home, headers=owner).json()["quotas"]["ai"]["remaining"] == 8
    assert event_payloads(submit(first, "本轮失败后重试", message=message, retry=True))[-1]["status"] == "complete"
    assert event_payloads(submit(first, "本轮失败后重试", message=message))[-1]["status"] == "complete"
    assert client.get(home, headers=owner).json()["quotas"]["ai"]["used"] == 1
    for index in range(6):
        assert event_payloads(submit(first, f"正常回答 {index}"))[-1]["status"] == "complete"
    held = str(uuid4())
    with ThreadPoolExecutor(max_workers=2) as pool:
        underway = pool.submit(submit, first, "等我停止", message=held)
        assert stop_ready.wait(5)
        current = client.get(first + "/" + held, headers=owner).json()
        assert current["status"] == "running"
        overview = client.get(home, headers=owner).json()
        assert overview["quotas"]["ai"] == {"used": 7, "pending": 1, "remaining": 0, "limit": 8}
        assert overview["quota_states"]["ai"] == "all_reserved"
        excluded = submit(second, "另一个会话的并发请求")
        assert excluded.status_code == 429 and excluded.json()["error"]["code"] == "quota_all_reserved"
        stopped = client.put(first + "/" + held + "/stop", headers=owner, json={"attempt_id": current["attempt_id"]})
        assert stopped.json()["status"] == "stopped"
        assert event_payloads(underway.result(timeout=5))[-1]["status"] == "stopped"
    assert client.get(home, headers=owner).json()["quotas"]["ai"]["remaining"] == 1
    assert event_payloads(submit(second, "停止后的新回答"))[-1]["status"] == "complete"
    assert submit(second, "真的用完额度后").json()["error"]["code"] == "quota_exhausted"
    entries = client.get(home + "/usage?kind=ai", headers=owner).json()
    assert sum(item["state"] == "consumed" for item in entries) == 8
    linked = next(item["result"] for item in entries if item["result"] and item["result"]["message_id"] == message)
    assert linked == {"view": "chat", "id": conversations[0], "message_id": message, "title": "本轮失败后重试"}
    released = next(item for item in entries if item["state"] == "released")
    assert released["outcome"] == "用户停止生成" and released["outcome_code"] == "interrupted"
    assert released["result"]["message_id"] == held


def test_chart_birth_settings_require_confirmation_and_retain_old_snapshot(client):
    owner = session_headers(register_user(client))
    stranger = session_headers(register_user(client))
    profiles = f"{API}/me/profiles"
    birth = {"year": 2024, "month": 11, "day": 3, "birth_time": None}
    item = client.post(profiles, headers=owner, json={"name": "秋生", "birth": birth}).json()
    profile_url = f"{profiles}/{item['id']}"
    settings_url = profile_url + "/birth-settings"
    response = client.get(f"{API}/astro/places", params={"q": "New York"}).json()
    city = response["items"][0]
    site = {"place": city["name"], "timezone": city["timezone"], "latitude": city["latitude"],
            "longitude": city["longitude"], "place_source": {"source": "geonames", "precision": "city",
                                                            "id": city["id"], "version": response["version"]}}
    local_birth = {**birth, "birth_time": "01:30", "timezone": city["timezone"], "fold": 1}
    chart_input = {"profile_id": item["id"], "birth": local_birth, **{key: value for key, value in site.items() if key != "timezone"}}
    chart = client.post(f"{API}/readings/astro", headers={**owner, "Idempotency-Key": uuid4().hex}, json=chart_input)
    assert chart.status_code == 200, chart.text
    original = chart.json()
    assert original["result"]["utc"] == "2024-11-03T06:30:00+00:00"
    assert original["snapshot"]["configuration"]["place_source"]["id"] == city["id"]
    assert client.get(profile_url, headers=owner).json()["birth"]["birth_time"] is None

    update = {"birth_time": "01:30", "time_precision": "minute", "location": site}
    assert client.put(settings_url, headers=stranger, json=update).status_code == 404
    ambiguous = client.put(settings_url, headers=owner, json=update)
    assert ambiguous.status_code == 422
    assert ambiguous.json()["error"]["code"] == "repeated_birth_time"
    update["fold"] = 0
    assert client.put(settings_url, headers=owner, json={**update, "location": {**site, "longitude": 10}}).status_code == 422
    saved = client.put(settings_url, headers=owner, json=update)
    assert saved.status_code == 200, saved.text
    assert saved.json()["is_default"]
    assert saved.json()["birth"]["timezone"] == "America/New_York"
    assert saved.json()["details"]["latitude"] == city["latitude"]
    archive = f"{API}/readings/{original['id']}"
    assert client.get(archive, headers=owner).json()["result"]["utc"] == original["result"]["utc"]
    assert client.get(archive, headers=stranger).status_code == 404

    reset = {"place": "东京", "latitude": 35.68, "longitude": 139.69, "timezone": "Asia/Tokyo",
             "place_source": {"source": "manual", "precision": "coordinates"}}
    relocation = client.post(f"{API}/readings/advanced-astro", headers={**owner, "Idempotency-Key": uuid4().hex},
                             json={"method": "relocation", "first": chart_input, "location": reset})
    assert relocation.status_code == 200, relocation.text
    output = relocation.json()["result"]
    assert output["chart"]["utc"] == output["members"][0]["chart"]["utc"]
    assert output["chart"]["timezone"] == "Asia/Tokyo"
    assert output["members"][0]["chart"]["timezone"] == "America/New_York"

    point_free = client.post(f"{API}/readings/astro", headers={**owner, "Idempotency-Key": uuid4().hex},
                             json={"birth": local_birth, "planets_only": True})
    assert point_free.status_code == 200, point_free.text
    assert point_free.json()["result"]["ascendant"] is None


def test_personal_period_reuses_exact_events_and_saves_owned_snapshot(client):
    owner = session_headers(register_user(client))
    stranger = session_headers(register_user(client))
    path = f"{API}/readings/astro-period"
    payload = {"date": "2024-02-29", "period": "week", "timezone": "America/New_York"}
    sample = client.post(f"{API}/personal-period/example", json=payload).json()
    assert sample["start"] == "2024-02-26"
    assert sample["end"] == "2024-03-03"
    event = sample["events"][0]
    assert event["window_orb"] == 3
    assert any(mark["kind"] == "exact" and mark["utc"] == event["exact_at"] for mark in event["day_marks"])
    key = "~".join(str(event[field]) for field in ("first", "second", "angle", "exact_at"))
    day = client.post(f"{API}/personal-daily/example", json={
        "day": event["date"], "timezone": payload["timezone"], "event": key,
    }).json()
    assert day["facts"]["events"][0]["observed_at"] == event["exact_at"]
    assert day["facts"]["events"][0]["marks"] == event["day_marks"]

    month = client.post(f"{API}/personal-period/example", json={**payload, "period": "month"}).json()
    assert month["end"] == "2024-02-29"
    year = client.post(f"{API}/personal-period/example", json={**payload, "period": "year"}).json()
    assert len(year["sections"]) == 12 and year["sections"][1]["end"] == "2024-02-29"
    assert {item["first"] for item in year["events"]} <= {"jupiter", "saturn", "uranus", "neptune", "pluto"}
    dst_week = client.post(f"{API}/personal-period/example", json={**payload, "date": "2024-03-10"}).json()
    daylight_hours = (datetime.fromisoformat(dst_week["utc_end"]) - datetime.fromisoformat(dst_week["utc_start"])).total_seconds() / 3600
    assert daylight_hours == 167

    profiles = f"{API}/me/profiles"
    birth = {"year": 2000, "month": 1, "day": 1, "timezone": "Europe/London"}
    item = client.post(profiles, headers=owner, json={"name": "测试档案", "birth": birth}).json()
    payload["profile_id"] = item["id"]
    assert client.post(path + "/preview", headers=stranger, json=payload).status_code == 404
    unknown = client.post(path + "/preview", headers=owner, json=payload).json()
    assert unknown["natal"]["mode"] == "date" and unknown["events"] == []
    update = {"birth_time": "12:00", "time_precision": "minute"}
    settings_url = f"{profiles}/{item['id']}/birth-settings"
    assert client.put(settings_url, headers=owner, json=update).status_code == 200
    preview = client.post(path + "/preview", headers=owner, json=payload).json()
    assert preview["natal"]["ascendant"] is None and preview["events"][0] == event
    headers = {**owner, "Idempotency-Key": uuid4().hex}
    invalid = client.post(path, headers=headers, json={**payload, "source_revision": unknown["subject"]["revision"]})
    assert invalid.status_code == 409
    payload["source_revision"] = preview["subject"]["revision"]
    saved = client.post(path, headers=headers, json=payload)
    assert saved.status_code == 200, saved.text
    record = saved.json()
    assert record["saved"]
    assert record["result"]["events"][0]["day_marks"] == preview["events"][0]["day_marks"]
    params = {"profile_id": item["id"], "day": payload["date"], "search": "出生档案"}
    listing = client.get(f"{API}/readings/summaries", headers=owner, params=params)
    assert listing.status_code == 200, listing.text
    row, = listing.json()["items"]
    assert row["id"] == record["id"] and row["profile_name"] == item["name"]
    assert row["input_source"] == "出生档案"
    assert client.get(f"{API}/readings/summaries", headers=stranger, params=params).json()["items"] == []
    archive = f"{API}/readings/{record['id']}"
    assert client.get(archive, headers=stranger).status_code == 404
    assert client.put(settings_url, headers=owner, json={**update, "birth_time": "13:00"}).status_code == 200
    assert client.get(archive, headers=owner).json()["result"] == record["result"]
    assert client.post(path, headers=headers, json=payload).json()["id"] == record["id"]


def test_daily_and_workspace_use_owned_natal_basis(client):
    owner = headers_for(client, email=f"{uuid4().hex}@example.com")
    other = headers_for(client, email=f"{uuid4().hex}@example.com")
    birth = {"year": 2000, "month": 1, "day": 1, "birth_time": "12:00", "timezone": "Europe/London"}
    details = {"city": "伦敦", "latitude": 51.5074, "longitude": -0.1278}
    profile = client.post(f"{API}/me/profiles", json={"name": "联验档案", "birth": birth, "details": details}, headers=owner)
    assert profile.status_code == 201, profile.text
    profile_id = profile.json()["id"]
    day = {"day": "2025-01-01", "timezone": "Asia/Shanghai"}
    daily_url = f"{API}/readings/personal-daily/{profile_id}/preview"
    daily = client.post(daily_url, json=day, headers=owner)
    assert daily.status_code == 200, daily.text
    assert daily.json()["facts"]["events"][0]["second"] == "jupiter"
    assert client.post(daily_url, json=day, headers=other).status_code == 404
    assert client.post(daily_url, json=day).status_code == 401
    assert client.post(f"{API}/personal-daily/example", json=day).json()["sample"]

    natal_input = {"birth": birth, "profile_id": profile_id, "latitude": 51.5074, "longitude": -0.1278}
    natal = client.post(f"{API}/readings/astro/preview", json=natal_input, headers=owner)
    assert natal.status_code == 200
    assert natal.json()["ascendant"] == daily.json()["facts"]["natal"]["ascendant"]
    assert client.post(f"{API}/readings/astro/preview", json=natal_input, headers=other).status_code == 404

    event = daily.json()["facts"]["events"][0]
    mark = next(mark for mark in event["marks"] if mark["kind"] == "exact")
    payload = {"natal_input": natal_input, "instant": mark["utc"], "timezone": "Asia/Shanghai"}
    preview = client.post(f"{API}/readings/astro-transit/preview", json=payload, headers=owner)
    assert preview.status_code == 200
    assert preview.json()["natal"]["ascendant"] == natal.json()["ascendant"]
    assert preview.json()["active"][0]["phase"] == "exact"
    result = preview.json()
    aspect = next(item for item in result["active"] if all(item[key] == event[key] for key in ("first", "second", "angle")))
    assert abs(aspect["separation"] - event["angle"]) < 0.003
    window = aspect["window"]
    observed = datetime.fromisoformat(result["utc"])
    lower = datetime.fromisoformat(window["checked_from"])
    upper = datetime.fromisoformat(window["checked_until"])
    assert lower <= datetime.fromisoformat(window["start"] or window["checked_from"]) <= observed
    assert observed <= datetime.fromisoformat(window["end"] or window["checked_until"]) <= upper
    assert client.post(f"{API}/readings/astro-transit/preview", json=payload, headers=other).status_code == 404

    saved = create_reading(client, "astro-transit", payload, owner)
    assert saved.status_code in (200, 201), saved.text
    assert saved.json()["result"]["natal"]["utc"] == natal.json()["utc"]
    assert next(item for item in saved.json()["result"]["active"] if item["id"] == aspect["id"])["window"] == window


def test_personal_daily_event_handoff_is_owned_verified_and_immutable(client):
    owner, stranger = (session_headers(register_user(client)) for _ in range(2))
    profiles = f"{API}/me/profiles"
    birth = {"year": 2000, "month": 1, "day": 1, "birth_time": "12:00", "timezone": "Europe/London"}
    response = client.post(profiles, headers=owner, json={"name": "行运测试", "birth": birth})
    assert response.status_code == 201, response.text
    profile_id = response.json()["id"]
    day = {"day": "2025-01-01", "timezone": "Asia/Shanghai"}
    preview = client.post(f"{API}/readings/personal-daily/{profile_id}/preview", json=day, headers=owner).json()
    event = preview["facts"]["events"][1]
    payload = {**day, "profile_id": profile_id, "source_revision": preview["source_revision"],
               "selected_event": event["id"]}
    path = f"{API}/readings/astro-daily"
    headers = {**owner, "Idempotency-Key": uuid4().hex}
    assert client.post(path, headers={**stranger, "Idempotency-Key": uuid4().hex}, json=payload).status_code == 404
    assert client.post(path, headers=headers, json={**payload, "selected_event": "unverified-event"}).status_code == 404
    saved = client.post(path, headers=headers, json=payload)
    assert saved.status_code == 200, saved.text
    snapshot = saved.json()
    assert snapshot["result"]["event"] == event
    assert snapshot["snapshot"]["configuration"]["timezone"] == day["timezone"]
    archive = f"{API}/readings/{snapshot['id']}"
    conversations = f"{API}/ai/conversations"
    context = {"role": "astrologer", "reading_id": snapshot["id"]}
    assert client.post(conversations, headers=stranger, json=context).status_code == 404
    response = client.post(conversations, headers=owner, json=context)
    assert response.status_code in (200, 201), response.text
    _, facts = reading_snapshot(SimpleNamespace(**{**snapshot, "id": UUID(snapshot["id"])}))
    assert facts[snapshot["id"] + "#/event"].pointer == "/event"
    assert client.put(f"{profiles}/{profile_id}/birth-settings", headers=owner, json={"birth_time": "13:00"}).status_code == 200
    assert client.post(path, headers={**headers, "Idempotency-Key": uuid4().hex}, json=payload).status_code == 409
    assert client.post(path, headers=headers, json=payload).json()["id"] == snapshot["id"]
    assert client.get(archive, headers=owner).json()["result"] == snapshot["result"]
    assert client.get(archive, headers=stranger).status_code == 404


def test_dice_book_retries_use_the_original_result_and_question(client):
    owner, stranger = (session_headers(register_user(client)) for _ in range(2))
    for kind, question in (("dice", "周末先做哪件事？"), ("book", "关于今天的安排")):
        draft = {"question": question}
        key = uuid4().hex
        first = create_reading(client, kind, draft, owner, key)
        assert first.status_code == 200, first.text
        saved = first.json()
        retry = create_reading(client, kind, draft, owner, key)
        path = f"{API}/readings/{saved['id']}"
        assert retry.json() == client.get(path, headers=owner).json() == saved
        assert saved["request_data"]["question"] == question
        assert client.get(path, headers=stranger).status_code == 404
        if kind == "dice":
            result = saved["result"]
            assert [face["label"] for face in result["faces"]] == [
                result["planet"], result["sign_name"], f"第{result['house']}宫",
            ]
        else:
            assert saved["result"]["entry_id"] and saved["result"]["answer"]
        assert create_reading(client, kind, {"question": "另一件事"}, owner, key).status_code == 409


def test_dream_actions_save_privately_without_fetching_the_model(client):
    owner, stranger = (session_headers(register_user(client)) for _ in range(2))
    root = f"{API}/readings"
    for intent in ("record", "review"):
        payload = {"text": "窗外一直下雨。我站在门边。", "intent": intent}
        key = uuid4().hex
        response = create_reading(client, "dream", payload, owner, key)
        assert response.status_code == 200, response.text
        item = response.json()
        assert item["saved"] and item["request_data"] == payload
        assert item["result"] == {"mood": "", "fragments": ["窗外一直下雨。", "我站在门边。"], "people": []}
        assert create_reading(client, "dream", payload, owner, key).json() == item
        assert client.get(f"{root}/{item['id']}", headers=stranger).status_code == 404
    assert client.get(f"{API}/ai/conversations", headers=owner).json() == []


def test_profile_deletion_preview_preserves_prior_reading(client):
    owner = session_headers(register_user(client))
    other = session_headers(register_user(client))
    profiles = f"{API}/me/profiles"
    assert client.get(profiles, headers=owner).json() == []
    first = client.post(profiles, headers=owner, json={"name": "第一份", "birth": BIRTH}).json()
    second = client.post(profiles, headers=owner, json={"name": "第二份", "birth": BIRTH}).json()
    first_url = f"{profiles}/{first['id']}"
    second_url = f"{profiles}/{second['id']}"
    assert client.put(f"{second_url}/default", headers=owner).json()["is_default"]
    assert client.get(f"{second_url}/deletion-preview", headers=other).status_code == 404
    assert client.get(f"{second_url}/deletion-preview", headers=owner).json() == {
        "last": False, "next_default": "第一份",
    }
    reading = create_reading(client, "bazi", {"profile_id": second["id"]}, owner)
    assert reading.status_code == 200, reading.text
    assert client.delete(second_url, headers=owner).status_code == 204
    assert client.get(profiles, headers=owner).json()[0]["is_default"]
    assert client.get(f"{first_url}/deletion-preview", headers=owner).json() == {
        "last": True, "next_default": None,
    }
    assert client.delete(first_url, headers=owner).status_code == 204
    assert client.get(profiles, headers=owner).json() == []
    assert client.get(f"{API}/readings/{reading.json()['id']}", headers=owner).json() == reading.json()


def test_journal_version_checks_preserve_other_device_updates(client):
    owner = session_headers(register_user(client))
    other = session_headers(register_user(client))
    target = f"{API}/me/journal/2026-11-26"
    initial = {"title": "第一版", "body": "第一台设备", "expected_updated_at": None}
    saved = client.put(target, headers=owner, json=initial)
    assert saved.status_code == 200, saved.text
    previous_version = saved.json()["updated_at"]
    assert client.put(target, headers=owner, json=initial).json() == saved.json()
    second = {"title": "第二版", "body": "第二台设备", "expected_updated_at": previous_version}
    updated = client.put(target, headers=owner, json=second)
    assert updated.status_code == 200, updated.text
    current_version = updated.json()["updated_at"]
    assert current_version != previous_version
    assert client.put(target, headers=owner, json=second).json() == updated.json()
    conflict = client.put(target, headers=owner, json={**second, "body": "第一台设备的未同步草稿"})
    assert conflict.status_code == 409 and conflict.json()["error"]["code"] == "journal_changed"
    assert client.delete(target, headers=owner, params={"expected_updated_at": previous_version}).status_code == 409
    assert client.get(target, headers=owner).json() == updated.json()
    assert client.get(target, headers=other).status_code == 404
    assert client.delete(target, headers=owner, params={"expected_updated_at": current_version}).status_code == 204
    assert client.put(target, headers=owner, json=second).status_code == 409
    assert client.get(target, headers=owner).status_code == 404


def test_imported_birthday_and_share_visibility_states(client):
    owner = session_headers(register_user(client))
    other = session_headers(register_user(client))
    profile = client.post(f"{API}/me/profiles", headers=owner, json={"name": "私人称呼", "birth": BIRTH})
    assert profile.status_code == 201
    event_id = str(uuid4())
    events = f"{API}/me/events"
    event = {
        "title": "勿发布的标题", "note": "勿发布的备注", "date": "2020-05-01",
        "birthday": True, "repeat": "每年", "source_profile_id": profile.json()["id"],
        "timezone": "America/New_York", "lunar": {"year": 2020, "month": 4, "day": 1, "leap_month": True},
    }
    saved = client.put(f"{events}/{event_id}", json=event, headers=owner)
    assert saved.status_code == 200 and saved.json()["date"] == "2020-05-23", saved.text
    duplicate = client.put(f"{events}/{uuid4()}", json=event, headers=owner)
    assert duplicate.status_code == 409 and duplicate.json()["error"]["code"] == "birthday_already_imported"
    assert client.put(f"{events}/{event_id}", json=event, headers=owner).json() == saved.json()

    shares = f"{API}/shares"
    source = {"birthday": True, "event_id": event_id}
    preview = client.post(f"{shares}/preview", json=source, headers=owner)
    assert preview.status_code == 200, preview.text
    assert client.get(shares, headers=owner).json() == []
    assert client.post(f"{shares}/preview", json=source, headers=other).status_code == 404
    published = client.post(shares, json=source, headers=owner)
    assert published.status_code == 201, published.text
    share_id = published.json()["id"]
    url = f"{shares}/{share_id}"
    public = client.get(url)
    assert public.status_code == 200 and public.headers["cache-control"] == "no-store"
    assert {key: public.json()[key] for key in preview.json()} == preview.json()
    assert all(value not in public.text for value in (event["title"], event["note"], "私人称呼", "2020-05-23"))
    assert client.delete(url, headers=other).status_code == 204
    assert client.get(url).status_code == 200
    assert client.delete(url, headers=owner).status_code == 204
    assert client.get(url).json()["error"]["code"] == "share_revoked"

    expiring = client.post(shares, json=source, headers=owner).json()
    execute_in_test_db(client, update(ReadingShare).where(ReadingShare.id == UUID(expiring["id"])).values(
        expires_at=utc_now() - timedelta(seconds=1),
    ))
    active = client.post(shares, json=source, headers=owner).json()
    assert client.get(f"{shares}/{expiring['id']}").json()["error"]["code"] == "share_expired"
    assert client.get(f"{shares}/{uuid4()}").json()["error"]["code"] == "share_not_found"
    assert [item["id"] for item in client.get(shares, headers=owner).json()] == [active["id"]]
    listing = client.get(shares, headers=owner, params={"include_inactive": True}).json()
    assert [(item["id"], item["state"]) for item in listing] == [
        (active["id"], "active"), (expiring["id"], "expired"), (share_id, "revoked"),
    ]
    assert client.get(shares, headers=other, params={"include_inactive": True}).json() == []


def test_feedback_request_retries_share_one_receipt(client):
    owner = session_headers(register_user(client))
    other = session_headers(register_user(client))
    route = f"{API}/me/feedback"
    payload = {"category": "使用反馈", "body": "保留的反馈", "platform": "web", "request_id": str(uuid4())}
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, retried = list(pool.map(lambda _: client.post(route, headers=owner, json=payload), range(2)))
    assert first.status_code == retried.status_code == 201
    assert first.json() == retried.json()
    assert client.post(route, headers=owner, json={**payload, "body": "新内容"}).status_code == 409
    assert client.get(route, headers=owner).json() == [first.json()]
    assert client.get(route, headers=other).json() == []


def test_replacing_bound_email_requires_current_password_and_new_code(client):
    owner = session_headers(register_user(client))
    old_email, email = (f"{uuid4().hex}@example.com" for _ in range(2))
    auth = f"{API}/auth"
    first = {"email": old_email, "code": request_code(client, old_email, "bind_email", headers=owner),
             "current_password": PASSWORD}
    assert client.post(f"{auth}/email/bind", headers=owner, json=first).json()["email"] == old_email
    assert client.post(f"{auth}/email/code", headers=owner, json={"email": email}).status_code == 409
    address = {"email": email, "replace_existing": True}
    assert client.post(f"{auth}/email/code", headers=owner, json=address).status_code == 200
    assert client.post(f"{auth}/email/code", headers=owner, json=address).status_code == 429
    code = client.app.state.test_mail[email, "bind_email"]
    payload = {**address, "code": code, "current_password": PASSWORD}
    assert client.post(f"{auth}/email/bind", headers=owner, json={**payload, "current_password": "wrong-pass"}).status_code == 401
    invalid_code = ("0" if code[0] != "0" else "1") + code[1:]
    assert client.post(f"{auth}/email/bind", headers=owner, json={**payload, "code": invalid_code}).status_code == 401
    response = client.post(f"{auth}/email/bind", headers=owner, json=payload)
    assert response.status_code == 200 and response.json()["email"] == email, response.text
    credentials = {"password": PASSWORD, "transport": "bearer"}
    assert client.post(f"{auth}/login", json={**credentials, "identifier": old_email}).status_code == 401
    assert client.post(f"{auth}/login", json={**credentials, "identifier": email}).json()["account"]["email"] == email


def test_profile_display_gender_and_one_reading_direction(client):
    owner = session_headers(register_user(client))
    guest = session_headers(register_user(client))
    profiles = f"{API}/me/profiles"
    def add(name, gender, birth, **details):
        res = client.post(profiles, headers=owner, json={
            "name": name, "birth": birth, "details": {"gender": gender, **details},
        })
        assert res.status_code == 201, res.text
        return res.json()["id"]
    first = add("甲", "女", BIRTH)
    second = add("乙", "男", BIRTH)
    legacy = add("丙", "旧自由文本", BIRTH)
    estimate = add("丁", "其他", {**BIRTH, "birth_time": None}, approximate_time="09:00")
    assert client.get(profiles, headers=owner).json()[0]["id"] == first
    assert client.put(f"{profiles}/{second}/default", headers=owner).json()["details"]["gender"] == "男"
    read = f"{API}/readings/bazi-study"
    def study(person, **extra):
        r = client.post(read, headers=owner, json={"members": [person], "chapter": "decade", **extra})
        assert r.status_code == 201 or r.status_code == 200, r.text
        return r.json()
    result = study(legacy, calculation_genders={legacy: "female"})
    member = result["result"]["members"][0]
    assert (member["chart"]["birth_gender"], member["gender_source"], member["profile_gender"]) == ("female", "this_reading", "旧自由文本")
    assert study(legacy)["result"]["members"][0]["chart"]["major_cycles"]["status"] == "need_gender"
    assert study(estimate)["result"]["members"][0]["chart"]["time_precision"] == "unknown"
    assert client.get(profiles, headers=guest).json() == []
    for identifier in (first, second, legacy, estimate):
        assert client.delete(f"{profiles}/{identifier}", headers=owner).status_code == 204
    assert client.get(profiles, headers=owner).json() == []
    assert client.get(f"{API}/readings/{result['id']}", headers=owner).json()["result"]["members"][0] == member


def test_interpretation_is_owner_scoped_replayable_and_context_versioned(client, question_model):
    owner = headers_for(client)
    item = create_reading(client, "tarot", {"spread_id": "single", "question": "这是私人提问"}, owner).json()
    url = f"{API}/readings/{item['id']}/interpretation"
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(client.post, url, headers=owner, json={}) for _ in range(2)]
        docs = [job.result().json() for job in futures]
    first = docs[0]
    assert first == docs[1] and first["reading_id"] == item["id"]
    assert first["summary"] == item["interpretation_preview"]["summary"]
    assert any(f["path"] == "/cards/0" for f in first["facts"])
    newer = client.post(url, headers=owner, json={"situation": {"stage": "复盘中"}}).json()
    assert newer["created_at"] != first["created_at"] and newer["action"] != first["action"]
    assert client.post(url, headers=owner, json={}).json() == first
    assert client.post(url, headers=headers_for(client), json={}).status_code == 404
    sample = client.get(f"{API}/readings/examples/star/interpretation").json()
    assert sample["audience"] == "example" and "私人提问" not in str(sample)
    execute_in_test_db(client, update(Reading).where(Reading.id == UUID(item["id"])).values(snapshot=None))
    old = client.post(url, headers=owner, json={}).json()
    assert old["snapshot_version"] is None and old["notice"]
    assert client.delete(f"{API}/readings/{item['id']}", headers=owner).status_code == 204
    assert client.post(url, headers=owner, json={}).status_code == 404


def test_wish_wall_keeps_only_approved_excerpt_and_withdraws_immediately(client):
    owner_login, other_login, reviewer_login = (register_user(client) for _ in range(3))
    owner, other, reviewer = map(session_headers, (owner_login, other_login, reviewer_login))
    client.app.state.settings = client.app.state.settings.model_copy(update={
        "community_reviewer_ids": (UUID(reviewer_login.json()["account"]["id"]),),
    })
    wish_id, public_id = str(uuid4()), str(uuid4())
    path = f"{API}/me/wishes/{wish_id}"
    secret = "这是本人私下的愿望" + uuid4().hex
    excerpt = "公开的单独一句" + uuid4().hex[:8]
    payload = {"body": secret, "action": "私下先试一天", "review_on": "2026-12-07", "timing": {"day": "2026-12-01"}}
    original = client.post(path, headers=owner, json=payload)
    assert original.status_code == 201 and original.json()["visibility_preference"] == "private"
    assert original.json()["wall_publication"] is None
    wall = f"{API}/wish-wall"
    link = f"{wall}/entries/{public_id}"
    consent = {"excerpt": excerpt, "consent": True, "submission_id": public_id}
    assert client.put(path + "/wall", headers=owner, json={"excerpt": excerpt}).status_code == 422
    assert client.put(path + "/wall", headers=other, json=consent).status_code == 404
    application = client.put(path + "/wall", headers=owner, json=consent)
    assert application.status_code == 200, application.text
    assert application.json()["wall_publication"] == {"id": public_id, "status": "pending", "excerpt": excerpt}
    assert link != path and client.get(link).status_code == 404
    queue = f"{API}/community/moderation/publications/wish"
    assert client.get(queue, headers=other).status_code == 403
    item = next(x for x in client.get(queue, headers=reviewer).json() if x["id"] == public_id)
    approval = {"decision": "approve", "expected_updated_at": item["updated_at"]}
    assert client.put(queue + "/" + public_id, headers=reviewer, json=approval).status_code == 200
    view = client.get(link, headers=other)
    assert view.headers["cache-control"] == "private, no-store"
    assert set(view.json()) == {"id", "excerpt", "created_at", "blessing_count", "blessed", "owner"}
    assert view.json()["excerpt"] == excerpt and secret not in view.text
    stale = {"Authorization": "Bearer " + "x" * 43}
    assert client.get(link, headers=stale).json() == client.get(link).json()
    assert excerpt in client.get(wall, headers=stale).json()
    assert client.get(wall + f"/entries?anchor={public_id}", headers=stale).json()[0]["id"] == public_id
    assert client.put(link + "/blessing", headers=stale).status_code == 401
    assert client.put(path, headers=owner, json={**payload, "body": secret + "修订"}).status_code == 200
    assert client.get(wall + f"/entries?anchor={public_id}", headers=other).json()[0]["id"] == public_id
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: client.put(link + "/blessing", headers=other), range(2)))
    assert [result.json()["blessing_count"] for result in results] == [1, 1]
    assert client.get(path, headers=owner).json()["blessing_count"] == 1
    assert client.put(link + "/block", headers=other).status_code == 204
    assert client.get(link, headers=other).status_code == 404
    assert excerpt not in client.get(wall, headers=other).json()
    block = client.get(f"{API}/community/me/relations?kind=blocks", headers=other).json()[0]
    social_block = client.get(f"{API}/social/blocks", headers=other).json()[0]
    assert block["id"] == social_block["id"] != owner_login.json()["account"]["id"]
    assert block["nickname"] == social_block["name"] == "匿名星友"
    assert client.delete(f"{API}/social/blocks/{block['id']}", headers=other).status_code == 204
    assert client.get(link, headers=other).status_code == 200
    assert client.put(link + "/block", headers=other).status_code == 204
    block = client.get(f"{API}/community/me/relations?kind=blocks", headers=other).json()[0]
    assert client.delete(f"{API}/community/me/relations/{block['id']}/block", headers=other).status_code == 204
    assert client.get(link).status_code == 200
    assert client.delete(path + "/wall", headers=owner).json()["wall_publication"]["status"] == "withdrawn"
    assert client.put(path + "/wall", headers=owner, json=consent).json()["wall_publication"]["status"] == "withdrawn"
    assert client.get(link).status_code == 404
    assert client.get(link, headers=stale).status_code == 404
    assert client.get(path, headers=other).status_code == 404
    assert client.get(path, headers=owner).json()["body"] == secret + "修订"


def test_incremental_answer_replay_is_attempt_scoped_and_settles_once(client):
    import asyncio

    from pydantic_ai.models.function import DeltaToolCall

    owner = headers_for(client, email=f"{uuid4().hex}@example.com")
    other = headers_for(client, email=f"{uuid4().hex}@example.com")
    conversation = client.post(f"{API}/ai/conversations", headers=owner, json={"role": "tarot"}).json()
    path = f"{API}/ai/conversations/{conversation['id']}/turns"
    body = {"task": "general", "client_message_id": str(uuid4()), "text": "逆位是什么意思？", "stream_version": 1}
    calls = []
    first, second = "先看牌面朝向。", "再回想自己的问题🌙。"

    async def stream(messages, info):
        calls.append(1)
        yield {0: DeltaToolCall(name=info.output_tools[0].name, json_args='{"text":"' + first)}
        await asyncio.sleep(0.35)
        yield {0: DeltaToolCall(json_args=second + '","source_ids":[]}')}

    client.app.state.agent = build_agent(AsyncOpenAI(api_key="unit-testing"), "test-model")
    client.app.state.agent.model = FunctionModel(stream_function=stream)
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(client.post, path, headers=owner, json=body) for _ in range(2)]
        streams = [event_payloads(job.result()) for job in jobs]
    assert len(calls) == 1
    for frames in streams:
        assert [f["text"] for f in frames if "seq" in f] == [first, second], frames
        assert [f["seq"] for f in frames if "seq" in f] == [1, 2]
        assert frames[-1]["reply"]["text"] == first + second
    final = streams[0][-1]
    resumed = {**body, "resume_attempt": final["attempt_id"], "after_seq": 1}
    assert [f.get("seq") for f in event_payloads(client.post(path, headers=owner, json=resumed))] == [2, None]
    assert client.post(path, headers=owner, json={**resumed, "resume_attempt": str(uuid4())}).status_code == 409
    assert client.post(path, headers=other, json=resumed).status_code == 404
    assert len(client.get(path, headers=owner).json()) == 1
    legacy = event_payloads(client.post(path, headers=owner, json={k: v for k, v in body.items() if k != "stream_version"}))
    assert legacy == [final]
    assert client.get(f"{API}/me/benefits", headers=owner).json()["quotas"]["ai"]["used"] == 1


def test_report_chapter_links_resolve_only_saved_owned_evidence(client):
    owner, stranger = (session_headers(register_user(client)) for _ in range(2))
    reading = create_reading(client, "tarot", {"spread_id": "timeline", "positions": [2, 17, 31]}, owner).json()
    report = client.post(f"{API}/reports", json={"reading_id": reading["id"], "template": "tarot"},
                         headers={**owner, "Idempotency-Key": uuid4().hex}).json()
    section = report["sections"][2]
    item = section["evidence"][0]
    path = f"{API}/reports/{report['id']}/chapters/{section['id']}/evidence/{item['id']}"
    response = client.get(path, headers=owner)
    assert response.status_code == 200 and "no-store" in response.headers["cache-control"]
    pin = response.json()
    assert pin["path"] == "/cards/1" and reading["result"]["cards"][1]["name"] in pin["original"]
    assert pin["chapter"] == section["id"] and pin["template_version"] == report["source"]["template_version"]
    assert client.get(path, headers=stranger).status_code == 404
    assert client.get(path.replace(section["id"], "chapter-9"), headers=owner).status_code == 404
    assert client.delete(f"{API}/readings/{reading['id']}", headers=owner).status_code == 204
    saved = client.get(path, headers=owner).json()
    assert saved["original"] is None and saved["reading_id"] is None and saved["excerpt"] == item["excerpt"]


def test_report_chat_imports_only_the_selected_owned_report(client):
    owner, stranger = (session_headers(register_user(client)) for _ in range(2))
    report_ids = []
    for position in (4, 9):
        reading = create_reading(client, "tarot", {"positions": [position]}, owner).json()
        response = client.post(
            f"{API}/reports", headers={**owner, "Idempotency-Key": uuid4().hex},
            json={"reading_id": reading["id"], "template": "tarot"},
        )
        assert response.status_code == 200, response.text
        report_ids.append(response.json()["id"])
    selected, alternate = report_ids
    compose = f"{API}/ai/conversations"
    payload = {"role": "report", "report_id": selected}
    candidate_path = f"{API}/ai/roles/tarot/reports"
    assert {item["id"] for item in client.get(candidate_path, headers=owner).json()["items"]} == set(report_ids)
    assert client.get(candidate_path, headers=stranger).json()["items"] == []
    assert client.get(f"{API}/ai/roles/astrologer/reports", headers=owner).json()["items"] == []
    assert client.post(compose, headers=owner, json={**payload, "role": "astrologer"}).status_code == 422
    assert client.post(compose, headers=owner, json={**payload, "role": "tarot"}).status_code == 201
    assert client.post(compose, headers=stranger, json=payload).status_code == 404
    session = client.post(compose, headers=owner, json=payload).json()
    assert session["report_id"] == selected and session["reading_id"] is None
    assert "sections" not in session
    assert client.post(compose, headers=owner, json=payload).json()["id"] == session["id"]
    assert client.post(compose, headers=owner, json={**payload, "report_id": alternate}).json()["id"] != session["id"]
    path = f"{compose}/{session['id']}/turns"
    body = {"client_message_id": str(uuid4()), "text": "按报告的第一节讲讲", "task": "reading", "reference_report_id": selected}
    assert client.post(path, headers=owner, json={**body, "reference_report_id": alternate}).status_code == 409

    def model(messages, info):
        returned = {
            part.tool_name: part.content for msg in messages for part in msg.parts
            if isinstance(part, ToolReturnPart)
        }
        assert "measured_aspect" not in {tool.name for tool in info.function_tools}
        if "read_snapshot" not in returned:
            return ModelResponse(parts=[ToolCallPart("read_snapshot", {})])
        snapshot = returned["read_snapshot"]
        assert snapshot["source_id"] == selected and snapshot["snapshot"]["kind"] == "report"
        section = snapshot["evidence"][0]
        assert section["preview"] and section["id"].startswith(selected + "#section/")
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {
            "text": "先读报告第一节", "source_ids": [selected], "points": [], "follow_up": None,
        })])

    client.app.state.agent = build_agent(AsyncOpenAI(api_key="unit-testing"), "test-model")
    with client.app.state.agent.override(model=FunctionModel(model)):
        result = event_payloads(client.post(path, headers=owner, json=body))[-1]
    assert result["status"] == "complete", result
    citations = result["reply"]["citations"]
    assert citations[0]["report_id"] == selected and citations[0]["reading_id"] is None
    evidence = f"{path}/{body['client_message_id']}/citation"
    assert client.get(evidence, headers=owner, params={"source_id": selected}).status_code == 200
    assert client.get(evidence, headers=stranger, params={"source_id": selected}).status_code == 404


@pytest.mark.parametrize("environment", ["production", "test"])
def test_unlimited_quota_requires_configured_admin_and_exact_username(environment):
    owner = uuid4()
    settings = Settings(_env_file=None, environment=environment, production_admin_account_id=owner,
                        cookie_secure=True, web_origins=("https://example.test",))
    assert has_unlimited_quota(Account(id=owner, username="admin", is_development_admin=False), settings)
    assert not has_unlimited_quota(Account(id=owner, username="another_admin", is_development_admin=False), settings)
    assert not has_unlimited_quota(Account(id=uuid4(), username="admin", is_development_admin=False), settings)


def test_partial_daily_deep_reading_and_default_profile_use_real_facts(client):
    owner = session_headers(register_user(client))
    birth = {"year": 1996, "month": 5, "day": 12}
    profile = client.post(f"{API}/me/profiles", headers=owner, json={"name": "默认资料", "birth": birth}).json()
    reading_route = f"{API}/readings/personal-daily/{profile['id']}/preview"
    day = client.post(reading_route, headers=owner, json={"day": "2026-12-04"}).json()
    snapshot = create_reading(client, "astro-daily", {"profile_id": profile["id"], "day": day["day"],
                                                     "source_revision": day["source_revision"]}, owner)
    assert snapshot.status_code == 200, snapshot.text
    record = snapshot.json()
    assert record["result"]["event"] is None
    assert record["result"]["overview"]["natal_signs"]["太阳"] == "金牛座"
    assert "出生时刻" not in record["result"]["overview"]["action"]
    compose = f"{API}/ai/conversations"
    chat = client.post(compose, headers=owner, json={"role": "astrologer", "reading_id": record["id"]}).json()["id"]
    path = f"{compose}/{chat}/turns"

    def model(messages, info):
        prompt = json.loads(messages[0].parts[-1].content)
        if prompt["task"] == "reading":
            result = prompt["verified_reading"]["snapshot"]["result"]
            assert result["overview"]["natal_signs"]["太阳"] == "金牛座"
        elif prompt["question"] == "我最近总是心神不宁":
            personal = prompt["verified_default_profile"]
            assert personal["natal_signs"]["太阳"] == "金牛座" and not personal["has_houses"]
            assert "1996" not in json.dumps(personal, ensure_ascii=False)
        else:
            assert "verified_default_profile" not in prompt
        return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, {"text": "先挑一件可以核实的小事。"})])

    client.app.state.agent = build_agent(AsyncOpenAI(api_key="unit-testing"), "test-model")
    benefits = f"{API}/me/benefits"
    with client.app.state.agent.override(model=FunctionModel(model)):
        assert client.post(benefits + "/trial", headers=owner).json()["quotas"]["deep"]["limit"] == 5
        first = {"client_message_id": str(uuid4()), "task": "reading", "text": "请深度解读这一天"}
        for request in [first, first, *[{**first, "client_message_id": str(uuid4())} for _ in range(4)]]:
            result = event_payloads(client.post(path, headers=owner, json=request))[-1]
            assert result["status"] == "complete", result
            assert result["reply"]["citations"][0]["reading_id"] == record["id"]
        exhausted = client.post(path, headers=owner, json={**first, "client_message_id": str(uuid4())})
        assert exhausted.status_code == 429 and exhausted.json()["error"]["code"] == "quota_exhausted"
        ordinary = f"{API}/ai/roles/astrologer/room/turns"
        for question in ("我最近总是心神不宁", "什么是本命盘？"):
            result = event_payloads(client.post(ordinary, headers=owner, json={
                "client_message_id": str(uuid4()), "task": "general", "text": question,
            }))[-1]
            assert result["status"] == "complete", result
    quotas = client.get(benefits, headers=owner).json()["quotas"]
    assert quotas["deep"] == {"limit": 5, "used": 5, "pending": 0, "remaining": 0}
    assert quotas["ai"]["used"] == 2


def test_account_avatar_publication_versions_and_restart(client):
    from io import BytesIO

    from PIL import Image

    user = register_user(client)
    owner = session_headers(user)
    subject = user.json()["account"]["id"]
    other = session_headers(register_user(client))
    me = f"{API}/me/avatar"
    settings = f"{API}/community/me/profile"
    profile = f"{API}/community/profiles/{subject}"
    assert client.put(settings, headers=owner, json={"avatar": "moon"}).status_code == 200
    assert client.get(me, headers=owner).json()["avatar"] == "moon"
    choice = {"kind": "system", "system_id": "P33", "request_id": str(uuid4()), "expected_version": 0}
    assert client.put(me, headers=owner, json=choice).json()["version"] == 1
    assert client.put(me, headers=owner, json=choice).json()["version"] == 1
    gate = {"enabled": True, "show_avatar": True}
    assert client.put(settings, headers=owner, json=gate).json()["avatar"] == "P33"
    assert client.get(profile, headers=other).json()["avatar"] == "P33"
    image = Image.new("RGB", (80, 40), "red")
    image.paste((0, 0, 255), (40, 0, 80, 40))
    exif = Image.Exif()
    exif[274] = 6
    exif[306] = "2001:02:03 04:05:06"
    raw = BytesIO()
    image.save(raw, "JPEG", exif=exif)
    params = {"expected_version": 1, "request_id": str(uuid4()), "x": 50, "y": 100}
    upload = me + "/upload"
    assert client.put(upload, headers=owner, params=params, content=b"unreadable").status_code == 422
    assert client.put(upload, headers=owner, params=params, content=b"x" * (5 * 1024 * 1024 + 1)).status_code == 413
    oversized = BytesIO()
    Image.new("1", (4001, 3000)).save(oversized, "PNG")
    assert client.put(upload, headers=owner, params=params, content=oversized.getvalue()).status_code == 413
    assert client.get(me, headers=owner).json()["avatar"] == "P33"
    first = client.put(upload, headers=owner, params=params, content=raw.getvalue())
    assert first.status_code == 200, first.text
    assert client.put(upload, headers=owner, params=params, content=raw.getvalue()).json() == first.json()
    assert client.put(upload, headers=owner, params={**params, "y": 0}, content=raw.getvalue()).status_code == 409
    assert first.json()["version"] == 2 and first.json()["avatar"] == f"private-photo:{subject}:2"
    assert client.get(profile, headers=other).json()["avatar"] == f"photo:{subject}:2"
    private = f"{API}/avatars/private/{subject}/2/192.jpg"
    public = f"{API}/avatars/public/{subject}/2/192.jpg"
    assert client.get(private, headers=other).status_code == client.get(private).status_code == 404
    own = client.get(private, headers=owner)
    shown = client.get(public, headers=other)
    assert "no-store" in shown.headers["cache-control"] and own.content == shown.content
    clean = Image.open(BytesIO(own.content))
    assert clean.size == (192, 192) and clean.format == "JPEG" and not clean.getexif()
    assert clean.getpixel((96, 96))[2] > 230  # The bottom of the oriented portrait is blue.
    assert Image.open(BytesIO(client.get(public.replace("192.jpg", "96.jpg")).content)).size == (96, 96)
    with TestClient(create_app(client.app.state.settings)) as rebooted:
        assert rebooted.get(private, headers=owner).content == own.content
    for payload in [{**gate, "show_avatar": False}, {**gate, "enabled": False}]:
        assert client.put(settings, headers=owner, json=payload).status_code == 200
        assert client.get(public, headers=other).status_code == client.get(public).status_code == 404
        assert "avatar" not in client.get(profile, headers=other).json()
        assert client.get(private, headers=owner).content == own.content
    assert client.put(settings, headers=owner, json=gate).status_code == 200
    assert client.put(f"{API}/community/me/relations/{subject}/block", headers=other).status_code in (200, 204)
    assert client.get(public, headers=other).status_code == 404
    assert client.get(public).status_code == 200
    assert client.put(me, headers=owner, json={**choice, "request_id": str(uuid4())}).status_code == 409
    reset = {"kind": "restore", "expected_version": 2, "request_id": str(uuid4())}
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=2) as pool:
        writes = list(pool.map(lambda _: client.put(me, headers=owner, json={**reset, "request_id": str(uuid4())}).status_code, range(2)))
    assert sorted(writes) == [200, 409]
    assert client.get(me, headers=owner).json()["avatar"] == "moon"
    assert client.get(public).status_code == client.get(private, headers=owner).status_code == 404
