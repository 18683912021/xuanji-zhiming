import asyncio
import base64
import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from secrets import token_bytes, token_hex
from time import monotonic, time
from xml.etree import ElementTree

import httpx2
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from app.core.config import Settings
from app.payments.models import VirtualPaymentOrder

MAX_PUSH_BYTES = 64 * 1024
QUERY_PATH = "/xpay/query_order"


class ProviderError(RuntimeError):
    def __init__(self, code: int | None = None):
        super().__init__("WeChat virtual payment request failed")
        self.code = code


def compact_json(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def sign_payload(key: str, body: str, endpoint: str | None = None) -> str:
    content = body if endpoint is None else f"{endpoint}&{body}"
    return hmac.new(key.encode(), content.encode(), hashlib.sha256).hexdigest()


def checkout_data(settings: Settings, order: VirtualPaymentOrder, session_key: str) -> dict[str, str]:
    app_key = settings.wechat_virtual_pay_app_key
    assert app_key is not None
    payload = compact_json({
        "offerId": settings.wechat_virtual_pay_offer_id,
        "buyQuantity": 1,
        "env": 0,
        "currencyType": "CNY",
        "productId": order.product_id,
        "goodsPrice": order.price_fen,
        "outTradeNo": order.number,
        "attach": order.number,
    })
    return {
        "mode": "short_series_goods",
        "signData": payload,
        "paySig": sign_payload(app_key.get_secret_value(), payload, "requestVirtualPayment"),
        "signature": sign_payload(session_key, payload),
    }


class WeChatPay:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.http = httpx2.AsyncClient(base_url="https://api.weixin.qq.com", timeout=6, trust_env=False)
        self.token = ""
        self.token_expiry = 0.0
        self.token_lock = asyncio.Lock()

    async def close(self) -> None:
        await self.http.aclose()

    async def _post(self, path: str, body: str, params: dict | None = None) -> dict:
        try:
            response = await self.http.post(
                path, params=params, content=body.encode(), headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx2.HTTPError, ValueError):
            raise ProviderError() from None
        if not isinstance(payload, dict):
            raise ProviderError()
        code = payload.get("errcode", 0)
        if code != 0:
            raise ProviderError(code if type(code) is int else None)
        return payload

    async def _access_token(self) -> str:
        async with self.token_lock:
            if self.token and monotonic() < self.token_expiry:
                return self.token
            app_secret = self.settings.wechat_app_secret
            assert app_secret is not None
            response = await self._post("/cgi-bin/stable_token", compact_json({
                "grant_type": "client_credential",
                "appid": self.settings.wechat_app_id,
                "secret": app_secret.get_secret_value(),
                "force_refresh": False,
            }))
            token, expires_in = response.get("access_token"), response.get("expires_in")
            if not isinstance(token, str) or not token or not isinstance(expires_in, int):
                raise ProviderError()
            self.token = token
            self.token_expiry = monotonic() + max(0, expires_in - 60)
            return token

    async def _call(self, path: str, data: dict, *, signed: bool = False) -> dict:
        body = compact_json(data)
        token = await self._access_token()
        params = {"access_token": token}
        if signed:
            app_key = self.settings.wechat_virtual_pay_app_key
            assert app_key is not None
            params["pay_sig"] = sign_payload(app_key.get_secret_value(), body, path)
        try:
            return await self._post(path, body, params)
        except ProviderError as error:
            if error.code not in (40001, 40014, 42001):
                raise
            async with self.token_lock:
                if self.token == token:
                    self.token_expiry = 0
            params["access_token"] = await self._access_token()
            return await self._post(path, body, params)

    async def query_order(self, number: str, open_id: str) -> dict:
        payload = await self._call(QUERY_PATH, {
            "openid": open_id, "env": 0, "order_id": number,
        }, signed=True)
        order = payload.get("order")
        if not isinstance(order, dict):
            raise ProviderError()
        return order

    async def acknowledge_delivery(self, number: str) -> None:
        await self._call("/xpay/notify_provide_goods", {"order_id": number, "env": 0})


def parse_xml(data: bytes) -> ElementTree.Element:
    if len(data) > MAX_PUSH_BYTES or re.search(br"<\!(?:DOCTYPE|ENTITY)\b", data, re.IGNORECASE):
        raise ValueError("invalid XML")
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError:
        raise ValueError("invalid XML") from None
    if root.tag != "xml":
        raise ValueError("invalid XML root")
    return root


def push_digest(*fields: str) -> str:
    return hashlib.sha1("".join(sorted(fields)).encode()).hexdigest()


@dataclass(frozen=True)
class PushCodec:
    token: str
    key: bytes
    app_id: str

    @classmethod
    def configured(cls, settings: Settings) -> "PushCodec | None":
        token, encoded = settings.wechat_push_token, settings.wechat_push_encoding_aes_key
        if token is None or encoded is None or not settings.wechat_app_id:
            return None
        value = encoded.get_secret_value()
        if not re.fullmatch(r"[A-Za-z0-9+/]{43}", value):
            return None
        return cls(token.get_secret_value(), base64.b64decode(value + "="), settings.wechat_app_id) if token.get_secret_value() else None

    def verify_url(self, timestamp: str, nonce: str, signature: str) -> bool:
        return hmac.compare_digest(push_digest(self.token, timestamp, nonce), signature)

    def _cipher(self) -> Cipher:
        return Cipher(algorithms.AES(self.key), modes.CBC(self.key[:16]))

    def read(self, timestamp: str, nonce: str, signature: str, body: bytes) -> ElementTree.Element:
        fields = parse_xml(body).findall("Encrypt")
        if len(fields) != 1 or not fields[0].text:
            raise ValueError("missing encrypted message")
        encrypted = fields[0].text
        expected = push_digest(self.token, timestamp, nonce, encrypted)
        if not hmac.compare_digest(expected, signature):
            raise ValueError("invalid push signature")
        cipher_bytes = base64.b64decode(encrypted, validate=True)
        decrypt = self._cipher().decryptor()
        unpad = padding.PKCS7(256).unpadder()
        raw = unpad.update(decrypt.update(cipher_bytes) + decrypt.finalize()) + unpad.finalize()
        if len(raw) < 20:
            raise ValueError("invalid push envelope")
        end = 20 + int.from_bytes(raw[16:20], "big")
        if end > len(raw) or not hmac.compare_digest(raw[end:], self.app_id.encode()):
            raise ValueError("wrong app id")
        return parse_xml(raw[20:end])

    def reply(self, message: bytes) -> str:
        raw = token_bytes(16) + len(message).to_bytes(4, "big") + message + self.app_id.encode()
        pad = padding.PKCS7(256).padder()
        encrypt = self._cipher().encryptor()
        encrypted = base64.b64encode(encrypt.update(pad.update(raw) + pad.finalize()) + encrypt.finalize()).decode()
        timestamp, nonce = str(int(time())), token_hex(8)
        root = ElementTree.Element("xml")
        for key, value in (
            ("Encrypt", encrypted), ("MsgSignature", push_digest(self.token, timestamp, nonce, encrypted)),
            ("TimeStamp", timestamp), ("Nonce", nonce),
        ):
            ElementTree.SubElement(root, key).text = value
        return ElementTree.tostring(root, encoding="unicode")
