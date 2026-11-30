import hmac
from collections.abc import Callable
from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert

from app.accounts.auth import Actor, Member
from app.accounts.models import Account, BirthProfile
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.readings import rules
from app.readings.astro import VERSION as ASTRO_VERSION
from app.readings.astro import AstroInput, build_astro, moon_phase
from app.readings.bazi import BAZI_VERSION, BirthInput, build_bazi, compare_pillars, validate_zone
from app.readings.models import Reading

router = APIRouter(prefix="/readings", tags=["体验记录"])
catalog_router = APIRouter(tags=["星座与历法"])

type Question = Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)]
type RequestKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=72)]
type Sign = Literal[
    "aries",
    "taurus",
    "gemini",
    "cancer",
    "leo",
    "virgo",
    "libra",
    "scorpio",
    "sagittarius",
    "capricorn",
    "aquarius",
    "pisces",
]
type ReadingKind = Literal[
    "bazi", "match-bazi", "bazi-study", "astro", "tarot", "daily", "oracle", "liuyao", "dice", "book", "dream"
]
type TarotSpread = Literal["single", "timeline", "relationship", "choices", "review"]
type TarotSlot = Annotated[int, Field(ge=0, le=len(rules.cards) - 1)]
type TarotPositions = Annotated[list[TarotSlot], Field(min_length=1, max_length=3)]


class ReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: ReadingKind
    request_data: dict
    result: dict
    rules_version: str
    saved: bool
    note: str
    created_at: datetime


class TarotInput(BaseModel):
    spread_id: TarotSpread = "single"
    question: Question = ""
    positions: TarotPositions | None = None
    draw_id: UUID | None = None

    @model_validator(mode="after")
    def validate_positions(self) -> "TarotInput":
        if self.draw_id is not None and self.positions is None:
            raise ValueError("请选择牌组中的牌。")
        if self.positions is not None and (
            len(set(self.positions)) != len(rules.spreads[self.spread_id]["positions"])
            or len(self.positions) != len(set(self.positions))
        ):
            raise ValueError("请选择对应数量的不同牌背。")
        return self


class TarotRevealInput(BaseModel):
    spread_id: TarotSpread
    draw_id: UUID
    positions: TarotPositions

    @model_validator(mode="after")
    def validate_positions(self) -> "TarotRevealInput":
        if len(self.positions) > len(rules.spreads[self.spread_id]["positions"]) or len(
            set(self.positions)
        ) != len(self.positions):
            raise ValueError("请选择牌阵中尚未翻开的牌。")
        return self


class OracleInput(BaseModel):
    question: Question = ""
    topic: Literal["general", "relationship", "work", "study", "life"] = "general"


class QuestionInput(BaseModel):
    question: Question = ""


class BookInput(QuestionInput):
    previous_answer: Annotated[str, StringConstraints(max_length=128)] | None = None


class DreamInput(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    mood: Literal["平静", "好奇", "紧张", "欣喜", "困惑"]


class LiuyaoInput(BaseModel):
    question: Question = ""
    lines: Annotated[list[Literal[6, 7, 8, 9]], Field(min_length=6, max_length=6)] | None = None


class BaziInput(BaseModel):
    birth: BirthInput | None = None
    profile_id: UUID | None = None
    late_zi: bool = False
    split_zi: bool = False
    minute_precision: bool = False
    longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)] | None = None
    city: Annotated[str, StringConstraints(strip_whitespace=True, max_length=36)] | None = None
    gender: Literal["male", "female"] | None = None

    @model_validator(mode="after")
    def exact_source(self) -> "BaziInput":
        if (self.birth is None) == (self.profile_id is None):
            raise ValueError("请选择出生档案或直接录入一份生辰。")
        if self.late_zi and self.split_zi:
            raise ValueError("请在子初换日与早晚子时中选择一种口径。")
        return self


class SaveInput(BaseModel):
    saved: bool | None = None
    note: Annotated[str, StringConstraints(max_length=4000)] | None = None


class BaziPairInput(BaseModel):
    first_id: UUID
    second_id: UUID
    boundary: Literal["midnight", "late", "split"] = "midnight"
    first_longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)] | None = None
    second_longitude: Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)] | None = None

    @model_validator(mode="after")
    def check_pair(self) -> "BaziPairInput":
        if self.first_id == self.second_id:
            raise ValueError("请为八字合盘选择两份不同档案。")
        if (self.first_longitude is None) != (self.second_longitude is None):
            raise ValueError("使用真太阳时时，请填写双方的出生地经度。")
        return self


def local_date(timezone: str) -> date:
    try:
        return utc_now().astimezone(validate_zone(timezone)).date()
    except ValueError as error:
        raise ApiError(422, "invalid_timezone", "请输入有效的 IANA 时区。") from error


async def owned_reading(db: DbSession, account: Account, reading_id: UUID) -> Reading:
    item = await db.scalar(
        select(Reading).where(Reading.id == reading_id, Reading.account_id == account.id)
    )
    if item is None:
        raise ApiError(404, "reading_not_found", "体验记录不存在。")
    return item


def check_replay(item: Reading, request_data: dict) -> ReadingOut:
    if item.request_data != request_data:
        raise ApiError(409, "idempotency_conflict", "该请求编号已用于不同的输入。")
    return ReadingOut.model_validate(item)


async def save_reading(
    db: DbSession,
    account: Account,
    kind: ReadingKind,
    key: str,
    request_data: dict,
    version: str,
    calculate: Callable[[], dict],
) -> ReadingOut:
    query = select(Reading).where(
        Reading.account_id == account.id, Reading.kind == kind, Reading.idempotency_key == key
    )
    existing = await db.scalar(query)
    if existing is not None:
        return check_replay(existing, request_data)

    await db.execute(
        insert(Reading)
        .values(
            account_id=account.id,
            kind=kind,
            idempotency_key=key,
            request_data=request_data,
            result=calculate(),
            rules_version=version,
        )
        .on_duplicate_key_update(id=Reading.id)
    )
    result = check_replay((await db.scalars(query)).one(), request_data)
    await db.commit()
    return result


@catalog_router.get("/zodiac")
async def signs() -> list[dict]:
    return list(rules.signs.values())


@catalog_router.get("/zodiac/{sign}")
async def sign_detail(sign: Sign) -> dict:
    return rules.zodiac(sign)


@catalog_router.get("/fortune/{sign}")
async def fortune(
    sign: Sign,
    day: date | None = None,
    timezone: Annotated[str, Query(max_length=64)] = "Asia/Shanghai",
) -> dict:
    local_day = local_date(timezone)
    info = rules.zodiac(sign)
    return {
        "date": (day or local_day).isoformat(),
        "sign": sign,
        "summary": info["prompt"],
        "relationship": info["relationship"],
        "content_kind": "base_editorial",
        "content_version": rules.CATALOG_VERSION,
    }


@catalog_router.get("/calendar/day")
async def calendar(
    day: date | None = None,
    timezone: Annotated[str, Query(max_length=64)] = "Asia/Shanghai",
) -> dict:
    local_day = local_date(timezone)
    target = day or local_day
    if not 1901 <= target.year <= 2099:
        raise ApiError(422, "unsupported_date", "历法查询范围为 1901 至 2099 年。")
    return {**rules.calendar_day(target), "moon_phase": moon_phase(target, timezone)}


@catalog_router.get("/tarot/spreads")
async def tarot_spreads() -> list[dict]:
    return list(rules.spreads.values())


@catalog_router.get("/tarot/cards")
async def tarot_cards() -> list[dict]:
    return [
        {"index": index, "name": name, "upright": upright, "reversed": reversed_}
        for index, (name, upright, reversed_) in enumerate(rules.cards)
    ]


def tarot_seed(account: Account, spread: TarotSpread, draw_id: UUID) -> bytes:
    # Keep the same shuffle for the account across requests and renewed login sessions.
    material = f"tarot-v1:{account.created_at.timestamp()}:{spread}:{draw_id}"
    return hmac.digest(account.id.bytes, material.encode(), "sha256")


@router.post("/tarot/reveal")
async def reveal_tarot(payload: TarotRevealInput, account: Actor) -> dict:
    seed = tarot_seed(account, payload.spread_id, payload.draw_id)
    return rules.draw_tarot(payload.spread_id, payload.positions, seed=seed)["cards"][-1]


@router.post("/tarot")
async def tarot(payload: TarotInput, key: RequestKey, db: DbSession, account: Actor) -> ReadingOut:
    seed = tarot_seed(account, payload.spread_id, payload.draw_id) if payload.draw_id else None
    return await save_reading(
        db,
        account,
        "tarot",
        key,
        payload.model_dump(mode="json", exclude_none=True),
        rules.tarot_catalog["version"],
        lambda: rules.draw_tarot(payload.spread_id, payload.positions, seed=seed),
    )


@router.get("/daily-tarot")
async def current_daily_tarot(
    db: DbSession, account: Actor, timezone: Annotated[str, Query(max_length=64)] = "Asia/Shanghai"
) -> ReadingOut | None:
    day = local_date(timezone).isoformat()
    reading = await db.scalar(
        select(Reading).where(
            Reading.account_id == account.id, Reading.kind == "daily", Reading.idempotency_key == day
        )
    )
    return ReadingOut.model_validate(reading) if reading else None


@router.post("/daily-tarot")
async def daily_tarot(
    db: DbSession, account: Actor, timezone: Annotated[str, Query(max_length=64)] = "Asia/Shanghai"
) -> ReadingOut:
    day = local_date(timezone).isoformat()
    return await save_reading(
        db,
        account,
        "daily",
        day,
        {"date": day},
        rules.tarot_catalog["version"],
        lambda: rules.draw_tarot("single", daily=True),
    )


@router.post("/oracle")
async def oracle(
    payload: OracleInput, key: RequestKey, db: DbSession, account: Actor
) -> ReadingOut:
    return await save_reading(
        db, account, "oracle", key, payload.model_dump(), rules.CATALOG_VERSION, rules.draw_oracle
    )


@router.post("/liuyao")
async def liuyao(
    payload: LiuyaoInput, key: RequestKey, db: DbSession, account: Actor
) -> ReadingOut:
    return await save_reading(
        db,
        account,
        "liuyao",
        key,
        payload.model_dump(),
        "liuyao-1",
        lambda: rules.cast_liuyao(payload.lines),
    )


@router.post("/bazi")
async def bazi(payload: BaziInput, key: RequestKey, db: DbSession, account: Actor) -> ReadingOut:
    source = payload.model_dump(mode="json")
    for option in ("late_zi", "split_zi", "minute_precision"):
        if not source[option]:
            source.pop(option)
    for option in ("longitude", "city", "gender"):
        if source[option] is None:
            source.pop(option)
    city = payload.city
    gender = payload.gender
    minute_precision = payload.minute_precision
    if payload.profile_id is not None:
        query = select(Reading).where(
            Reading.account_id == account.id, Reading.kind == "bazi", Reading.idempotency_key == key
        )
        previous = await db.scalar(query)
        if previous is not None:
            return check_replay(previous, source)

        profile = await db.scalar(
            select(BirthProfile).where(
                BirthProfile.id == payload.profile_id, BirthProfile.account_id == account.id
            )
        )
        if profile is None:
            raise ApiError(404, "profile_not_found", "出生档案不存在。")
        birth = BirthInput.model_validate(profile.birth)
        city = city or profile.details.get("city")
        gender = gender or {"男": "male", "女": "female"}.get(profile.details.get("gender"))
        minute_precision = minute_precision or profile.details.get("time_precision") == "minute"
    else:
        assert payload.birth is not None
        birth = payload.birth

    return await save_reading(
        db,
        account,
        "bazi",
        key,
        source,
        BAZI_VERSION,
        lambda: {
            **build_bazi(
                birth,
                late_zi=payload.late_zi,
                longitude=payload.longitude,
                split_zi=payload.split_zi,
                minute_precision=minute_precision,
                gender=gender,
            ),
            "birth_snapshot": birth.model_dump(mode="json"),
            "birth_city": city,
        },
    )


@router.post("/match-bazi")
async def bazi_pair(
    payload: BaziPairInput, key: RequestKey, db: DbSession, account: Member
) -> ReadingOut:
    source = payload.model_dump(mode="json")
    existing = await db.scalar(
        select(Reading).where(
            Reading.account_id == account.id,
            Reading.kind == "match-bazi",
            Reading.idempotency_key == key,
        )
    )
    if existing is not None:
        return check_replay(existing, source)
    rows = await db.scalars(
        select(BirthProfile).where(
            BirthProfile.account_id == account.id,
            BirthProfile.id.in_([payload.first_id, payload.second_id]),
        )
    )
    profiles = {profile.id: profile for profile in rows}
    if len(profiles) != 2:
        raise ApiError(404, "profile_not_found", "一份或多份出生档案不存在。")

    def snapshot(profile_id: UUID, longitude: float | None) -> dict:
        profile = profiles[profile_id]
        birth = BirthInput.model_validate(profile.birth)
        precision = profile.details.get("time_precision")
        if precision is None:
            # Older profiles stored a clock value without recording its precision.
            precision = "minute" if birth.birth_time and birth.birth_time.second == 0 else "second"
        return {
            "name": profile.name,
            "chart": {
                **build_bazi(
                    birth,
                    late_zi=payload.boundary == "late",
                    split_zi=payload.boundary == "split",
                    longitude=longitude,
                    minute_precision=precision == "minute",
                ),
                "birth_snapshot": birth.model_dump(mode="json"),
                "birth_city": profile.details.get("city"),
            },
        }

    def calculate() -> dict:
        first = snapshot(payload.first_id, payload.first_longitude)
        second = snapshot(payload.second_id, payload.second_longitude)
        return {
            "first": first,
            "second": second,
            "relations": compare_pillars(first["chart"], second["chart"]),
        }

    return await save_reading(db, account, "match-bazi", key, source, "bazi-pair-1", calculate)


@router.post("/astro")
async def astro(payload: AstroInput, key: RequestKey, db: DbSession, account: Actor) -> ReadingOut:
    return await save_reading(
        db,
        account,
        "astro",
        key,
        payload.model_dump(mode="json"),
        ASTRO_VERSION,
        lambda: build_astro(payload),
    )


@router.post("/dice")
async def dice(
    payload: QuestionInput, key: RequestKey, db: DbSession, account: Actor
) -> ReadingOut:
    return await save_reading(
        db, account, "dice", key, payload.model_dump(), "dice-1", rules.roll_dice
    )


@router.post("/book")
async def book(payload: BookInput, key: RequestKey, db: DbSession, account: Actor) -> ReadingOut:
    return await save_reading(
        db,
        account,
        "book",
        key,
        payload.model_dump(exclude_none=True),
        "book-2",
        lambda: rules.open_book(payload.previous_answer),
    )


@router.post("/dream")
async def dream(payload: DreamInput, key: RequestKey, db: DbSession, account: Actor) -> ReadingOut:
    return await save_reading(
        db, account, "dream", key, payload.model_dump(), "dream-1", lambda: {"mood": payload.mood}
    )


@router.get("")
async def readings(
    db: DbSession,
    account: Actor,
    kind: ReadingKind | None = None,
    saved: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
) -> list[ReadingOut]:
    query = select(Reading).where(Reading.account_id == account.id)
    if kind is not None:
        query = query.where(Reading.kind == kind)
    if saved is not None:
        query = query.where(Reading.saved == saved)
    items = await db.scalars(
        query.order_by(Reading.created_at.desc(), Reading.id.desc()).limit(limit).offset(offset)
    )
    return [ReadingOut.model_validate(item) for item in items]


@router.get("/{reading_id}")
async def get_reading(reading_id: UUID, db: DbSession, account: Actor) -> ReadingOut:
    return ReadingOut.model_validate(await owned_reading(db, account, reading_id))


@router.patch("/{reading_id}", include_in_schema=False)
@router.put("/{reading_id}")
async def mark_saved(
    reading_id: UUID, payload: SaveInput, db: DbSession, account: Member
) -> ReadingOut:
    item = await owned_reading(db, account, reading_id)
    if payload.saved is not None:
        item.saved = payload.saved
    if payload.note is not None:
        item.note = payload.note
    await db.commit()
    return ReadingOut.model_validate(item)


@router.delete("/{reading_id}", status_code=204)
async def delete_reading(reading_id: UUID, db: DbSession, account: Actor):
    await db.delete(await owned_reading(db, account, reading_id))
    await db.commit()
