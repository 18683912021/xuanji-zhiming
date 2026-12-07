from datetime import date, datetime, time
from hashlib import sha256
from secrets import token_hex
from typing import Annotated, Literal
from uuid import UUID, uuid5

from fastapi import APIRouter, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)
from sqlalchemy import String, cast, delete, or_, select, update
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.exc import IntegrityError

from app.accounts import wechat
from app.accounts.auth import (
    COOKIE_NAME,
    DEVELOPMENT_ADMIN_USERNAME,
    AccountOut,
    Identity,
    Member,
    OptionalIdentity,
    SessionOut,
    Transport,
    account_out,
    current_visitor,
    issue_session,
    password_hash,
    password_matches,
)
from app.accounts.models import (
    Account,
    AccountFeedback,
    BirthProfile,
    JournalEntry,
    LoginSession,
    PasswordAttempt,
)
from app.accounts.verification import COOLDOWN, TTL, consume_code, issue_code, password_window
from app.benefits.quota import lock_account
from app.benefits.rewards import credit_inviter
from app.core.config import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.readings.astro_places import PlaceLocation, PlaceSource, birth_precision
from app.readings.bazi import BirthInput
from app.readings.models import Reading

router = APIRouter(prefix="/auth", tags=["账号"])
private = APIRouter(prefix="/me", tags=["个人资料"])

type Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=48)]
type Password = Annotated[
    str, StringConstraints(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)
]
type CurrentPassword = Annotated[
    str, StringConstraints(min_length=1, max_length=MAX_PASSWORD_LENGTH)
]
type Username = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[a-zA-Z][a-zA-Z0-9_]{2,23}$")
]
type WeChatCode = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=256)
]
type ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=48)]


class GuestInput(BaseModel):
    transport: Transport = "web"


type Code = Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]
type InviteCode = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9a-fA-F]{12}$")]


class LoginTarget(GuestInput):
    carry_reading_id: UUID | None = None


class LoginInput(LoginTarget):
    identifier: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=254)
    ] = Field(validation_alias=AliasChoices("identifier", "email"))
    password: CurrentPassword


class EmailInput(BaseModel):
    email: EmailStr


class EmailLoginInput(EmailInput):
    code: Code
    carry_reading_id: UUID | None = None


class ResetInput(EmailInput):
    code: Code
    password: Password


class RegisterInput(GuestInput):
    username: Username
    password: Password
    display_name: Name | None = None
    preserve_guest: bool = True
    invite_code: InviteCode | None = None


class CredentialsInput(BaseModel):
    username: Username | None = None
    password: Password | None = None
    current_password: CurrentPassword | None = None
    wechat_code: WeChatCode | None = None

    @model_validator(mode="after")
    def validate_change(self) -> "CredentialsInput":
        if self.username is None and self.password is None:
            raise ValueError("请输入用户名或新密码。")
        if (self.current_password is None) == (self.wechat_code is None):
            raise ValueError("请选择一种身份验证方式。")
        return self


class BindEmailCodeInput(EmailInput):
    replace_existing: bool = False


class BindEmailInput(BindEmailCodeInput):
    code: Code
    current_password: CurrentPassword | None = None
    wechat_code: WeChatCode | None = None

    @model_validator(mode="after")
    def validate_proof(self) -> "BindEmailInput":
        if (self.current_password is None) == (self.wechat_code is None):
            raise ValueError("请选择一种身份验证方式。")
        return self


class WeChatInput(BaseModel):
    code: WeChatCode
    carry_reading_id: UUID | None = None
    preserve_guest: bool = True
    invite_code: InviteCode | None = None


@router.get("/status")
async def auth_status(request: Request) -> dict[str, bool]:
    settings = request.app.state.settings
    return {
        "email_codes": settings.email_codes_enabled,
        "wechat_login": settings.wechat_login_enabled,
    }


@router.post("/send-code")
async def send_reset_code(payload: EmailInput, request: Request, db: DbSession) -> dict:
    email = payload.email.casefold()
    exists = await db.scalar(select(Account.id).where(Account.email == email)) is not None
    await issue_code(db, request.app.state.settings, email, "reset_password", exists)
    return {"cooldown": COOLDOWN, "expires_in": 300}


@router.post("/email/code")
async def send_bind_code(
    payload: BindEmailCodeInput, request: Request, db: DbSession, current: Identity
) -> dict:
    session, account = current
    settings = request.app.state.settings
    email = payload.email.casefold()
    require_email_change(
        account, email, payload.replace_existing,
        passwordless_allowed=bool(
            session.transport == "bearer" and account.wechat_open_id
            and settings.wechat_login_enabled and account.wechat_app_id == settings.wechat_app_id
        ),
    )
    exists = await db.scalar(select(Account.id).where(Account.email == email)) is not None
    if exists:
        raise ApiError(409, "email_in_use", "此邮箱已绑定其他账号。")
    await issue_code(db, settings, email, "bind_email", True, owner=account.id)
    return {"cooldown": COOLDOWN, "expires_in": 300}


@router.post("/guest", status_code=201)
async def guest(
    payload: GuestInput, request: Request, response: Response, db: DbSession
) -> SessionOut:
    account = Account()
    db.add(account)
    await db.flush()
    return await issue_session(db, request, response, account, payload.transport)


def normalize_new_username(value: str) -> str:
    username = value.lower()
    if username == DEVELOPMENT_ADMIN_USERNAME:
        raise ApiError(409, "username_in_use", "该用户名已被使用，请换一个。")
    return username


@router.post("/register", status_code=201)
async def register(
    payload: RegisterInput,
    request: Request,
    response: Response,
    db: DbSession,
    current: OptionalIdentity,
) -> SessionOut:
    username = normalize_new_username(payload.username)
    hashed = await password_hash(payload.password)
    account = None
    if current is not None:
        _, existing = current
        visitor = await db.get(Account, existing.id, with_for_update=True, populate_existing=True)
        if visitor is None or not visitor.is_guest:
            raise ApiError(409, "account_already_registered", "当前已登录，请先退出再注册新账号。")
        if payload.preserve_guest:
            account = visitor
            await db.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
    if account is None:
        account = Account()
        db.add(account)
    account.username = username
    account.display_name = payload.display_name or payload.username
    account.password_hash = hashed
    try:
        await db.flush()
        invitation = await credit_inviter(db, request.app.state.settings, account, payload.invite_code)
        result = await issue_session(db, request, response, account, payload.transport)
        return result.model_copy(update={"invitation": invitation})
    except IntegrityError as error:
        await db.rollback()
        raise ApiError(409, "username_in_use", "该用户名已被使用，请换一个。") from error


def throttle_key(account: Account | None, identifier: str = "") -> str:
    if account is not None:
        return f"account:{account.id}"
    return "unknown:" + sha256(identifier.encode()).hexdigest()


async def verify_account_password(
    db: DbSession, account: Account | None, password: str, *, identifier: str = ""
):
    window = await password_window(db, throttle_key(account, identifier))
    if not await password_matches(account.password_hash if account else None, password):
        window.attempts += 1
        await db.commit()
        raise ApiError(401, "invalid_credentials", "用户名、邮箱或密码不正确。")
    await db.delete(window)


@router.post("/login")
async def login(
    payload: LoginInput, request: Request, response: Response, db: DbSession
) -> SessionOut:
    identifier = payload.identifier.casefold()
    field = Account.email if "@" in identifier else Account.username
    account = await db.scalar(select(Account).where(field == identifier).with_for_update())
    await verify_account_password(db, account, payload.password, identifier=identifier)
    assert account is not None
    return await finish_login(
        db, request, response, account, payload.transport, payload.carry_reading_id
    )


@router.post("/email/login/code")
async def send_login_code(payload: EmailInput, request: Request, db: DbSession) -> dict:
    email = payload.email.casefold()
    owner = await db.scalar(select(Account.id).where(Account.email == email))
    await issue_code(db, request.app.state.settings, email, "email_login", owner is not None, owner=owner)
    return {"cooldown": COOLDOWN, "expires_in": int(TTL.total_seconds())}


@router.post("/email/login")
async def login_with_email(
    payload: EmailLoginInput, request: Request, response: Response, db: DbSession
) -> SessionOut:
    email = payload.email.casefold()
    account = await db.scalar(select(Account).where(Account.email == email).with_for_update())
    if account is None:
        raise ApiError(401, "code_expired", "验证码无效或已过期，请重新获取。")
    await consume_code(db, request.app.state.settings, email, "email_login", payload.code, owner=account.id)
    if account.wechat_open_id:
        await assign_wechat_username(db, account)
    return await finish_login(db, request, response, account, "web", payload.carry_reading_id)


@router.put("/credentials")
async def update_credentials(
    payload: CredentialsInput,
    request: Request,
    response: Response,
    db: DbSession,
    current: Identity,
) -> SessionOut:
    session, member = current
    if member.is_guest:
        raise ApiError(403, "account_required", "请先登录账号。")
    settings = request.app.state.settings
    open_id = None
    if payload.wechat_code is not None:
        if session.transport != "bearer" or not member.wechat_open_id:
            raise ApiError(403, "wechat_required", "请在小程序使用已绑定的微信验证。")
        open_id = await wechat.exchange_code(settings, payload.wechat_code)

    account = await db.get(Account, member.id, with_for_update=True, populate_existing=True)
    if account is None:
        raise ApiError(401, "session_expired", "当前会话已失效，请重新登录。")
    if open_id is not None:
        if account.wechat_app_id != settings.wechat_app_id or account.wechat_open_id != open_id:
            raise ApiError(403, "wechat_identity_mismatch", "请使用与当前账号绑定的微信授权。")
        await db.execute(
            delete(PasswordAttempt).where(PasswordAttempt.identifier == throttle_key(account))
        )
    else:
        assert payload.current_password is not None
        await verify_account_password(db, account, payload.current_password)
    if account.username is None:
        if payload.username is None:
            raise ApiError(422, "username_required", "请先设置跨端登录用户名。")
        account.username = normalize_new_username(payload.username)
    elif payload.username is not None and account.username != payload.username.lower():
        raise ApiError(409, "username_already_set", "当前账号已设置用户名。")
    if payload.password is not None:
        account.password_hash = await password_hash(payload.password)
    if account.password_hash is None:
        raise ApiError(422, "password_required", "请设置跨端登录密码。")
    try:
        await db.flush()
        await db.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
        return await issue_session(db, request, response, account, session.transport)
    except IntegrityError as error:
        await db.rollback()
        raise ApiError(409, "username_in_use", "该用户名已被使用，请换一个。") from error


def require_email_change(
    account: Account, email: str, replace_existing: bool, *, passwordless_allowed: bool = False
):
    if account.is_guest:
        raise ApiError(403, "account_required", "请先登录账号。")
    if account.email is not None and (not replace_existing or account.email == email):
        raise ApiError(409, "email_already_bound", "当前账号已绑定邮箱。")
    if account.password_hash is None and not passwordless_allowed:
        raise ApiError(409, "password_required", "请先设置登录密码。")


@router.post("/email/bind")
async def bind_email(
    payload: BindEmailInput, request: Request, db: DbSession, current: Identity
) -> AccountOut:
    session, member = current
    settings = request.app.state.settings
    open_id = None
    if payload.wechat_code is not None:
        if session.transport != "bearer" or not member.wechat_open_id:
            raise ApiError(403, "wechat_required", "请在小程序使用已绑定的微信验证。")
        open_id = await wechat.exchange_code(settings, payload.wechat_code)
    account = await db.get(Account, member.id, with_for_update=True, populate_existing=True)
    if account is None:
        raise ApiError(401, "session_expired", "当前会话已失效，请重新登录。")
    email = payload.email.casefold()
    require_email_change(account, email, payload.replace_existing, passwordless_allowed=open_id is not None)
    if open_id is not None:
        if account.wechat_app_id != settings.wechat_app_id or account.wechat_open_id != open_id:
            raise ApiError(403, "wechat_identity_mismatch", "请使用与当前账号绑定的微信授权。")
    else:
        assert payload.current_password is not None
        await verify_account_password(db, account, payload.current_password)
    await consume_code(db, settings, email, "bind_email", payload.code, owner=account.id)
    account.email = email
    try:
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        raise ApiError(409, "email_in_use", "此邮箱已绑定其他账号。") from error
    return account_out(account, request.app.state.settings)


@router.post("/reset-password", status_code=204)
async def reset_password(payload: ResetInput, request: Request, response: Response, db: DbSession):
    email = payload.email.casefold()
    await consume_code(db, request.app.state.settings, email, "reset_password", payload.code)
    account = await db.scalar(select(Account).where(Account.email == email).with_for_update())
    if account is None:
        raise ApiError(401, "code_expired", "验证码无效或已过期，请重新获取。")
    account.password_hash = await password_hash(payload.password)
    await db.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
    await db.execute(
        delete(PasswordAttempt).where(PasswordAttempt.identifier == throttle_key(account))
    )
    await db.commit()
    response.delete_cookie(
        COOKIE_NAME, path="/api", secure=request.app.state.settings.cookie_secure
    )


async def assign_wechat_username(db: DbSession, account: Account):
    if account.username is not None or account.password_hash is not None:
        return
    await db.refresh(account, with_for_update=True)
    if account.username is not None or account.password_hash is not None:
        return
    for attempt in range(3):
        try:
            async with db.begin_nested():
                account.username = "wx_" + token_hex(10)
                await db.flush()
            return
        except IntegrityError as error:
            if attempt == 2:
                raise ApiError(503, "wechat_retry", "暂时无法分配账号，请稍后重试。") from error
            await db.refresh(account, with_for_update=True)


async def get_wechat_account(
    db: DbSession, request: Request, app_id: str, open_id: str, preserve_guest: bool
) -> tuple[Account, bool]:
    account = await wechat.linked_account(db, app_id, open_id)
    if account is not None:
        return account, False
    visitor = await current_visitor(request, db) if preserve_guest else None
    account = (
        await db.get(Account, visitor.id, with_for_update=True, populate_existing=True)
        if visitor
        else None
    )
    if account is not None and not account.is_guest:
        if account.wechat_app_id == app_id and account.wechat_open_id == open_id:
            return account, False
        raise ApiError(409, "wechat_link_required", "当前访客已完成账号绑定，请重新登录。")
    if account is None:
        account = Account()
        db.add(account)
    account.display_name = "微信用户"
    account.wechat_app_id = app_id
    account.wechat_open_id = open_id
    try:
        await db.flush()
    except IntegrityError as error:
        await db.rollback()
        account = await wechat.linked_account(db, app_id, open_id)
        if account is None:
            raise ApiError(409, "wechat_retry", "微信账号绑定状态已变更，请重新发起登录。") from error
        return account, False
    return account, True


@router.post("/wechat")
async def wechat_login(
    payload: WeChatInput, request: Request, response: Response, db: DbSession
) -> SessionOut:
    settings = request.app.state.settings
    open_id = await wechat.exchange_code(settings, payload.code)
    account, created = await get_wechat_account(
        db, request, settings.wechat_app_id, open_id, payload.preserve_guest
    )
    await assign_wechat_username(db, account)
    if not created:
        result = await finish_login(db, request, response, account, "bearer", payload.carry_reading_id)
        return result.model_copy(update={"invitation": "existing" if payload.invite_code else None})

    # Rotate guest credentials before this account gains member privileges.
    await db.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
    invitation = await credit_inviter(db, settings, account, payload.invite_code)
    result = await issue_session(db, request, response, account, "bearer")
    return result.model_copy(update={"invitation": invitation})


@router.post("/wechat/bind")
async def bind_wechat(
    payload: WeChatInput, request: Request, db: DbSession, member: Member
) -> AccountOut:
    settings = request.app.state.settings
    open_id = await wechat.exchange_code(settings, payload.code)
    account = await db.get(Account, member.id, with_for_update=True, populate_existing=True)
    if account is None:
        raise ApiError(401, "session_expired", "当前会话已失效，请重新登录。")
    if account.wechat_open_id is not None and (
        account.wechat_app_id != settings.wechat_app_id or account.wechat_open_id != open_id
    ):
        raise ApiError(409, "wechat_already_linked", "此账号已经绑定另一个微信。")
    account.wechat_app_id = settings.wechat_app_id
    account.wechat_open_id = open_id
    try:
        await db.commit()
    except IntegrityError as error:
        await db.rollback()
        raise ApiError(409, "wechat_already_linked", "微信已绑定其他账号。") from error
    return account_out(account, request.app.state.settings)


async def finish_login(
    db: DbSession,
    request: Request,
    response: Response,
    account: Account,
    transport: Transport,
    carry_reading_id: UUID | None,
) -> SessionOut:
    carried = None
    if carry_reading_id is not None:
        visitor = await current_visitor(request, db)
        if visitor is not None:
            carried = await carry_reading(db, visitor, account, carry_reading_id)
    result = await issue_session(db, request, response, account, transport)
    return result.model_copy(update={"handoff_reading_id": str(carried) if carried else None})


async def carry_reading(db: DbSession, visitor: Account, account: Account, reading_id: UUID):
    item = await db.scalar(
        select(Reading)
        .where(Reading.account_id == visitor.id, Reading.id == reading_id)
        .with_for_update()
    )
    if item is None:
        return None
    if item.kind != "daily":
        item.account_id = account.id
        item.idempotency_key = "import-" + item.id.hex
        return item.id

    await db.execute(
        insert(Reading)
        .values(
            account_id=account.id,
            kind=item.kind,
            idempotency_key=item.idempotency_key,
            request_data=item.request_data,
            result=item.result,
            snapshot=item.snapshot,
            rules_version=item.rules_version,
            created_at=item.created_at,
        )
        .on_duplicate_key_update(id=Reading.id)
    )
    return await db.scalar(
        select(Reading.id).where(
            Reading.account_id == account.id,
            Reading.kind == "daily",
            Reading.idempotency_key == item.idempotency_key,
        )
    )


@router.get("/session")
async def session(request: Request, current: Identity) -> AccountOut:
    return account_out(current[1], request.app.state.settings)


@router.delete("/session", status_code=204)
async def logout(request: Request, response: Response, db: DbSession, current: Identity):
    await db.delete(current[0])
    await db.commit()
    response.delete_cookie(
        COOKIE_NAME, path="/api", secure=request.app.state.settings.cookie_secure
    )


class ProfileDetails(BaseModel):
    relation: ShortText = "本人"
    gender: ShortText = "暂不填写"
    city: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    current_city: ShortText = ""
    longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)] | None = None
    latitude: Annotated[float, Field(gt=-90, lt=90, allow_inf_nan=False)] | None = None
    place_source: PlaceSource | None = None
    time_precision: Literal["minute", "second"] | None = None
    approximate_time: Annotated[str, Field(pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$")] | None = None


class ProfileInput(BaseModel):
    name: Name
    birth: BirthInput
    details: ProfileDetails = ProfileDetails()

    @model_validator(mode="after")
    def validate_time_precision(self) -> "ProfileInput":
        clock = self.birth.birth_time
        precision = self.details.time_precision
        if clock and self.details.approximate_time:
            raise ValueError("请选择约时或已确认的出生时刻。")
        if precision and clock is None:
            raise ValueError("请先填写出生时刻。")
        if precision == "minute" and clock and (clock.second or clock.microsecond):
            raise ValueError("出生时刻精确到分钟时，请留空秒数。")
        return self


class ProfileOut(ProfileInput):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    is_default: bool


async def owned_profile(
    db: DbSession, account: Account, profile_id: UUID, *, lock: bool = False
) -> BirthProfile:
    query = select(BirthProfile).where(
        BirthProfile.id == profile_id, BirthProfile.account_id == account.id
    )
    profile = await db.scalar(query.with_for_update() if lock else query)
    if profile is None:
        raise ApiError(404, "profile_not_found", "出生档案不存在。")
    return profile


@private.get("/profiles")
async def list_profiles(
    db: DbSession, account: Member, limit: Annotated[int, Query(ge=1, le=100)] = 30
) -> list[ProfileOut]:
    records = await db.scalars(
        select(BirthProfile)
        .where(BirthProfile.account_id == account.id)
        .order_by(
            BirthProfile.is_default.desc(), BirthProfile.created_at.desc(), BirthProfile.id.desc()
        )
        .limit(limit)
    )
    return [ProfileOut.model_validate(record) for record in records]


@private.post("/profiles", status_code=201)
async def create_profile(payload: ProfileInput, db: DbSession, account: Member) -> ProfileOut:
    await lock_account(db, account.id)
    current_default = await db.scalar(
        select(BirthProfile.id)
        .where(BirthProfile.account_id == account.id, BirthProfile.is_default)
        .with_for_update()
    )
    profile = BirthProfile(
        account_id=account.id,
        name=payload.name,
        birth=payload.birth.model_dump(mode="json"),
        details=payload.details.model_dump(),
        is_default=current_default is None,
    )
    db.add(profile)
    await db.commit()
    return ProfileOut.model_validate(profile)


@private.get("/profiles/{profile_id}")
async def read_profile(profile_id: UUID, db: DbSession, account: Member) -> ProfileOut:
    return ProfileOut.model_validate(await owned_profile(db, account, profile_id))


@private.put("/profiles/{profile_id}")
async def update_profile(
    profile_id: UUID, payload: ProfileInput, db: DbSession, account: Member
) -> ProfileOut:
    await lock_account(db, account.id)
    profile = await owned_profile(db, account, profile_id, lock=True)
    profile.name = payload.name
    previous_zone = profile.birth.get("timezone", "Asia/Shanghai")
    profile.birth = payload.birth.model_dump(mode="json")
    previous = profile.details
    profile.details = {
        **payload.details.model_dump(),
        **{key: previous[key] for key in ("latitude", "place_source")
           if key in previous and key not in payload.details.model_fields_set
           and previous.get("city") == payload.details.city
           and previous.get("longitude") == payload.details.longitude
           and previous_zone == payload.birth.timezone},
    }
    if ("approximate_time" not in payload.details.model_fields_set
            and not payload.birth.birth_time
            and previous.get("approximate_time")):
        profile.details["approximate_time"] = previous["approximate_time"]
    await db.commit()
    return ProfileOut.model_validate(profile)


class ProfileBirthSettings(BaseModel):
    birth_time: time | None
    fold: Literal[0, 1] | None = None
    time_precision: Literal["minute", "second"] | None = None
    location: PlaceLocation | None = None


@private.put("/profiles/{profile_id}/birth-settings")
async def update_birth_settings(
    profile_id: UUID, payload: ProfileBirthSettings, db: DbSession, account: Member,
) -> ProfileOut:
    profile = await owned_profile(db, account, profile_id, lock=True)
    birth = {**profile.birth, "birth_time": payload.birth_time, "fold": payload.fold}
    details = {**profile.details}
    if location := payload.location:
        birth["timezone"] = location.timezone
        details.update(city=location.place, latitude=location.latitude, longitude=location.longitude,
                       place_source=location.place_source.model_dump() if location.place_source else None)
    try:
        updated = BirthInput.model_validate(birth)
    except ValidationError as error:
        raise RequestValidationError(error.errors()) from error
    details["time_precision"] = birth_precision(updated, payload.time_precision)
    if updated.birth_time is not None:
        details.pop("approximate_time", None)
    profile.birth = updated.model_dump(mode="json")
    profile.details = details
    await db.commit()
    return ProfileOut.model_validate(profile)


@private.put("/profiles/{profile_id}/default")
async def set_default_profile(profile_id: UUID, db: DbSession, account: Member) -> ProfileOut:
    await lock_account(db, account.id)
    profile = await owned_profile(db, account, profile_id, lock=True)
    if not profile.is_default:
        await db.execute(
            update(BirthProfile)
            .where(BirthProfile.account_id == account.id, BirthProfile.is_default)
            .values(is_default=False)
        )
        profile.is_default = True
    await db.commit()
    return ProfileOut.model_validate(profile)


@private.delete("/profiles/{profile_id}", status_code=204)
async def delete_profile(profile_id: UUID, db: DbSession, account: Member):
    await lock_account(db, account.id)
    profile = await owned_profile(db, account, profile_id, lock=True)
    await db.delete(profile)
    if profile.is_default:
        await db.flush()
        next_profile = await db.scalar(
            select(BirthProfile)
            .where(BirthProfile.account_id == account.id)
            .order_by(BirthProfile.created_at, BirthProfile.id)
            .limit(1)
            .with_for_update()
        )
        if next_profile is not None:
            next_profile.is_default = True
    await db.commit()


@private.get("/profiles/{profile_id}/deletion-preview")
async def preview_profile_deletion(profile_id: UUID, db: DbSession, account: Member):
    profile = await owned_profile(db, account, profile_id)
    following = await db.scalar(select(BirthProfile).where(
        BirthProfile.account_id == account.id, BirthProfile.id != profile_id,
    ).order_by(BirthProfile.created_at, BirthProfile.id).limit(1))
    return {"last": following is None, "next_default": following.name if profile.is_default and following else None}


class AccountDetails(BaseModel):
    bio: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""
    birth: date | None = None
    mbti: ShortText = ""
    theme: ShortText = "紫宸夜"
    public_birthday: bool = False
    public_sign: bool = False
    public_mbti: bool = False


class AccountUpdate(BaseModel):
    display_name: Name
    details: AccountDetails


@private.put("")
async def update_account(
    payload: AccountUpdate, request: Request, db: DbSession, account: Member
) -> AccountOut:
    account = await db.get(Account, account.id, with_for_update=True, populate_existing=True)
    account.display_name = payload.display_name
    account.details = {**(account.details or {}), **payload.details.model_dump(mode="json")}
    await db.commit()
    return account_out(account, request.app.state.settings)


class JournalInput(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]
    reading_id: UUID | None = None


class JournalWrite(JournalInput):
    detach_source: bool = False
    expected_updated_at: datetime | None = None


class JournalOut(JournalInput):
    model_config = ConfigDict(from_attributes=True)

    entry_date: date
    updated_at: datetime
    source_was_linked: bool


@private.get("/journal")
async def list_journal(
    db: DbSession,
    account: Member,
    before: date | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    q: Annotated[str, Query(max_length=120)] = "",
) -> list[JournalOut]:
    query = select(JournalEntry).where(JournalEntry.account_id == account.id)
    if before is not None:
        query = query.where(JournalEntry.entry_date < before)
    if q.strip():
        keyword = q.strip()
        query = query.where(or_(
            JournalEntry.title.contains(keyword, autoescape=True),
            JournalEntry.body.contains(keyword, autoescape=True),
            cast(JournalEntry.entry_date, String).contains(keyword, autoescape=True),
        ))
    entries = await db.scalars(query.order_by(JournalEntry.entry_date.desc()).limit(limit))
    return [JournalOut.model_validate(entry) for entry in entries]


@private.get("/journal/{entry_date}")
async def journal_entry(entry_date: date, db: DbSession, account: Member) -> JournalOut:
    entry = await db.scalar(
        select(JournalEntry).where(
            JournalEntry.account_id == account.id, JournalEntry.entry_date == entry_date
        )
    )
    if entry is None:
        raise ApiError(404, "journal_not_found", "这一天还没有日记。")
    return JournalOut.model_validate(entry)


@private.put("/journal/{entry_date}")
async def put_journal(
    entry_date: date, payload: JournalWrite, db: DbSession, account: Member
) -> JournalOut:
    await lock_account(db, account.id)
    current = await db.scalar(select(JournalEntry).where(
        JournalEntry.account_id == account.id, JournalEntry.entry_date == entry_date,
    ).with_for_update())
    if "expected_updated_at" in payload.model_fields_set and payload.expected_updated_at != (current.updated_at if current else None):
        same_source = current and (current.reading_id == payload.reading_id if payload.reading_id is not None
                                   else not payload.detach_source or not current.source_was_linked)
        if current and same_source and (current.title, current.body) == (payload.title, payload.body):
            return JournalOut.model_validate(current)
        raise ApiError(409, "journal_changed", "这一天的日记已在其他设备更新或删除。请先读取最新状态。")
    if payload.reading_id is not None and not await db.scalar(
        select(Reading.id).where(Reading.id == payload.reading_id, Reading.account_id == account.id)
    ):
        raise ApiError(404, "reading_not_found", "体验记录不存在。")
    values = {"title": payload.title, "body": payload.body, "updated_at": utc_now()}
    if payload.reading_id is not None or payload.detach_source:
        values["reading_id"] = payload.reading_id
        values["source_was_linked"] = payload.reading_id is not None
    await db.execute(
        insert(JournalEntry)
        .values(account_id=account.id, entry_date=entry_date, **values)
        .on_duplicate_key_update(**values)
    )
    entry = (
        await db.scalars(
            select(JournalEntry).where(
                JournalEntry.account_id == account.id,
                JournalEntry.entry_date == entry_date,
            ).execution_options(populate_existing=True)
        )
    ).one()
    await db.commit()
    return JournalOut.model_validate(entry)


@private.delete("/journal/{entry_date}", status_code=204)
async def delete_journal(entry_date: date, db: DbSession, account: Member, expected_updated_at: datetime | None = None):
    await lock_account(db, account.id)
    entry = await db.scalar(
        select(JournalEntry).where(
            JournalEntry.account_id == account.id, JournalEntry.entry_date == entry_date
        )
    )
    if entry is not None:
        if expected_updated_at is not None and entry.updated_at != expected_updated_at:
            raise ApiError(409, "journal_changed", "这一天的日记已更新，请先回看最新内容。")
        await db.delete(entry)
        await db.commit()


class FeedbackIn(BaseModel):
    category: Literal["使用反馈", "资料问题", "内容纠错", "隐私请求"]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
    platform: Literal["web", "mp-weixin"] | None = None


class FeedbackOut(FeedbackIn):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: Literal["received", "reviewing", "resolved"]
    created_at: datetime


class FeedbackWrite(FeedbackIn):
    request_id: UUID | None = None


@private.get("/feedback")
async def feedback_history(db: DbSession, account: Member) -> list[FeedbackOut]:
    items = await db.scalars(
        select(AccountFeedback)
        .where(AccountFeedback.account_id == account.id)
        .order_by(AccountFeedback.created_at.desc(), AccountFeedback.id.desc())
        .limit(50)
    )
    return [FeedbackOut.model_validate(item) for item in items]


@private.post("/feedback", status_code=201)
async def submit_feedback(payload: FeedbackWrite, db: DbSession, account: Member) -> FeedbackOut:
    details = payload.model_dump(exclude={"request_id"})
    item = AccountFeedback(account_id=account.id, **details)
    if payload.request_id is not None:
        await lock_account(db, account.id)
        item.id = uuid5(account.id, str(payload.request_id))
        previous = await db.get(AccountFeedback, item.id, with_for_update=True)
        if previous is not None:
            if any(getattr(previous, field) != value for field, value in details.items()):
                raise ApiError(409, "feedback_request_conflict", "提交编号已用于另一条反馈，请重新提交。")
            return FeedbackOut.model_validate(previous)
    db.add(item)
    await db.commit()
    return FeedbackOut.model_validate(item)
