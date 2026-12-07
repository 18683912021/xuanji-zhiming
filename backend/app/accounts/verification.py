import hmac
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from email.utils import formataddr, parseaddr
from html import escape
from secrets import randbelow
from typing import Literal
from uuid import UUID, uuid4

from anyio import CapacityLimiter, to_thread
from sqlalchemy import delete
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.accounts.models import EmailChallenge, PasswordAttempt
from app.core.config import Settings
from app.core.db import utc_now
from app.core.errors import ApiError

type Purpose = Literal["bind_email", "reset_password", "email_login"]

COOLDOWN = 30
TTL = timedelta(minutes=5)
MAX_CODE_ATTEMPTS = 5
MAX_PASSWORD_ATTEMPTS = 15
mail_slots = CapacityLimiter(2)
LABELS = {"bind_email": "绑定邮箱", "reset_password": "重设密码", "email_login": "登录"}


def _secret(settings: Settings) -> bytes:
    if not settings.email_codes_enabled or settings.auth_code_secret is None:
        raise ApiError(503, "email_unavailable", "邮件验证码服务暂不可用。")
    return settings.auth_code_secret.get_secret_value().encode()


def _code_hash(
    secret: bytes, email: str, purpose: Purpose, code: str, nonce: UUID, owner: UUID | None
) -> str:
    scope = f"{purpose}:{email}:{nonce}:{code}"
    if owner is not None:
        scope += f":{owner}"
    return hmac.digest(secret, scope.encode(), "sha256").hex()


def _code_message(sender: str, email: str, purpose: Purpose, code: str) -> EmailMessage:
    brand = "命盘说-万象有解"
    label = LABELS[purpose]
    message = EmailMessage()
    name, address = parseaddr(sender)
    message["Subject"] = f"【{brand}】{label}验证码"
    message["From"] = formataddr((name or brand, address))
    message["To"] = email
    message.set_content(
        f"你的{label}验证码是 {code}，5 分钟内有效。\n"
        "请妥善保管验证码。如非本人操作，请忽略这封邮件。"
    )
    message.add_alternative(
        f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
        <body style="margin:0;padding:28px 16px;background:#f4eff7;color:#2b2036;font-family:sans-serif">
        <div style="max-width:420px;margin:auto;padding:26px;background:#fff;border:1px solid #ddd2e5;border-radius:14px">
        <p style="margin:0;color:#6d527f;font-size:14px">{brand}</p>
        <h1 style="font-size:22px">{label}</h1>
        <p>请输入以下验证码完成验证。</p>
        <p style="padding:12px;background:#f6f0e1;letter-spacing:7px;font-size:32px;font-weight:bold">{escape(code)}</p>
        <p style="font-size:14px;line-height:1.6">验证码 5 分钟内有效。请妥善保管验证码。如非本人操作，请忽略这封邮件。</p>
        </div></body></html>""",
        subtype="html",
    )
    return message


def _send_smtp(settings: Settings, email: str, purpose: Purpose, code: str):
    message = _code_message(settings.smtp_sender, email, purpose, code)
    context = ssl.create_default_context()
    if settings.smtp_security == "tls":
        connection = smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=6, context=context
        )
    else:
        connection = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=6)
    with connection as smtp:
        if settings.smtp_security == "starttls":
            smtp.ehlo()
            smtp.starttls(context=context)
            smtp.ehlo()
        if settings.smtp_username and settings.smtp_password:
            smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        smtp.send_message(message)


async def deliver_code(settings: Settings, email: str, purpose: Purpose, code: str):
    await to_thread.run_sync(_send_smtp, settings, email, purpose, code, limiter=mail_slots)


async def issue_code(
    db: AsyncSession,
    settings: Settings,
    email: str,
    purpose: Purpose,
    entitled: bool,
    *,
    owner: UUID | None = None,
):
    secret = _secret(settings)
    now = utc_now()
    code = f"{randbelow(1_000_000):06}"
    nonce = uuid4()
    data = {
        "code_hash": _code_hash(secret, email, purpose, code, nonce, owner),
        "nonce": nonce,
        "attempts": 0,
        "expires_at": now + TTL if entitled else now,
        "resend_at": now + timedelta(seconds=COOLDOWN),
    }
    await db.execute(
        insert(EmailChallenge)
        .values(email=email, purpose=purpose, **data)
        .on_duplicate_key_update(email=EmailChallenge.email)
    )
    challenge = await db.get(EmailChallenge, (email, purpose), with_for_update=True)
    assert challenge is not None
    if challenge.nonce != nonce:
        if challenge.resend_at > now:
            raise ApiError(429, "code_cooldown", "验证码发送过于频繁，请稍后再试。")
        for key, value in data.items():
            setattr(challenge, key, value)
    await db.commit()

    if not entitled:
        # Reserve the same cooldown without sending mail for an inapplicable action.
        return
    try:
        await deliver_code(settings, email, purpose, code)
    except (OSError, smtplib.SMTPException) as error:
        await db.execute(
            delete(EmailChallenge).where(
                EmailChallenge.email == email,
                EmailChallenge.purpose == purpose,
                EmailChallenge.nonce == nonce,
            )
        )
        await db.commit()
        raise ApiError(503, "email_delivery_failed", "邮件暂时不能发送，请稍后重试。") from error


async def consume_code(
    db: AsyncSession,
    settings: Settings,
    email: str,
    purpose: Purpose,
    code: str,
    *,
    owner: UUID | None = None,
):
    secret = _secret(settings)
    row = await db.get(EmailChallenge, (email, purpose), with_for_update=True)
    if row is None or row.expires_at <= utc_now():
        raise ApiError(401, "code_expired", "验证码无效或已过期，请重新获取。")
    if row.attempts >= MAX_CODE_ATTEMPTS:
        raise ApiError(429, "code_attempts_exceeded", "验证码尝试次数已用完，请重新获取。")
    if not hmac.compare_digest(
        row.code_hash, _code_hash(secret, email, purpose, code, row.nonce, owner)
    ):
        row.attempts += 1
        await db.commit()
        raise ApiError(401, "code_invalid", "验证码不正确。")
    await db.delete(row)


async def password_window(
    db: AsyncSession, identifier: str, *, enforce: bool = True
) -> PasswordAttempt:
    now = utc_now()
    await db.execute(
        insert(PasswordAttempt)
        .values(identifier=identifier, attempts=0, expires_at=now + TTL)
        .on_duplicate_key_update(identifier=PasswordAttempt.identifier)
    )
    row = await db.get(PasswordAttempt, identifier, with_for_update=True)
    assert row is not None
    if row.expires_at <= now:
        row.attempts = 0
        row.expires_at = now + TTL
    if enforce and row.attempts >= MAX_PASSWORD_ATTEMPTS:
        raise ApiError(
            429, "password_attempts_exceeded", "密码尝试次数过多，请稍后重试或找回密码。"
        )
    return row
