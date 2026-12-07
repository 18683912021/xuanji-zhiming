import hmac
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from hashlib import sha256
from types import SimpleNamespace
from typing import Annotated, Literal
from uuid import UUID, uuid4

from anyio import CapacityLimiter, to_thread
from fastapi import APIRouter, Header, Query, Request, Response
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    computed_field,
    model_validator,
)
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.dialects.mysql import insert
from starlette.concurrency import run_in_threadpool

from app.accounts.auth import AccountOut, Actor, Member, account_out
from app.accounts.models import Account, BirthProfile
from app.content_ops import Client, current_placement
from app.core.beijing_time import BEIJING_TIME_ZONE, BEIJING_ZONE, beijing_day
from app.core.db import DbSession, utc_now
from app.core.errors import ApiError
from app.core.participation import eligible_accounts
from app.readings import dream as dream_rules
from app.readings import interpretation, personality, rules
from app.readings.advanced_astro import VERSION as ADVANCED_ASTRO_VERSION
from app.readings.advanced_astro import AdvancedInput, ChartMember, build_advanced
from app.readings.astro import NATAL_VERSION as ASTRO_VERSION
from app.readings.astro import (
    AstroInput,
    SunSignInput,
    build_astro,
    build_sun_sign,
    natal_example_input,
)
from app.readings.astro_period import VERSION as PERIOD_VERSION
from app.readings.astro_period import PeriodInput, build_period
from app.readings.astro_places import CATALOG_VERSION as PLACE_CATALOG_VERSION
from app.readings.astro_places import search_places
from app.readings.astro_transit import VERSION as TRANSIT_VERSION
from app.readings.astro_transit import TransitInput, build_transit
from app.readings.bazi import BAZI_VERSION, BirthInput, build_bazi, compare_pillars, validate_zone
from app.readings.calendar import calendar_detail, calendar_month, calendar_terms
from app.readings.fortune import FortunePeriod, fortune_for, unavailable_edition
from app.readings.liuyao import VERSION as LIUYAO_VERSION
from app.readings.liuyao import Topic, build_liuyao
from app.readings.models import Reading, ReadingInterpretation
from app.readings.oracle import VERSION as ORACLE_VERSION
from app.readings.oracle import OracleTopic, draw_oracle
from app.readings.personal_daily import VERSION as DAILY_ASTRO_VERSION
from app.readings.personal_daily import (
    PersonalDayEventInput,
    PersonalDayInput,
    daily_event_snapshot,
    daily_source_revision,
    example_day,
    profile_day,
    profile_natal_input,
)
from app.readings.snapshots import ReadingSnapshot, make_snapshot
from app.readings.synastry import VERSION as SYNASTRY_VERSION
from app.readings.synastry import SynastryInput, SynastryMember, build_synastry
from app.readings.tarot_question import review_question
from app.readings.ziwei import VERSION as ZIWEI_VERSION
from app.readings.ziwei import ZiweiInput, annual_state, build_ziwei, first_day, initial_chart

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
    "bazi", "match-bazi", "bazi-study", "astro", "astro-transit", "astro-period", "astro-daily", "match-astro", "advanced-astro",
    "tarot", "daily", "oracle", "liuyao", "dice", "book", "dream", "ziwei", "mbti", "guide"
]
type TarotSpread = Literal["single", "timeline", "relationship", "choices", "review"]
type TarotSlot = Annotated[int, Field(ge=0, le=len(rules.cards) - 1)]
type TarotPositions = Annotated[list[TarotSlot], Field(min_length=1, max_length=3)]
type TarotChoice = Annotated[str, StringConstraints(strip_whitespace=True, max_length=24)]
READING_TITLES = {
    "tarot": "塔罗占卜", "daily": "今日塔罗", "oracle": "占卜问签", "liuyao": "六爻问事",
    "bazi": "八字命盘", "bazi-study": "八字解读", "match-bazi": "八字合盘", "astro": "西洋本命盘",
    "dice": "星座骰子", "book": "答案之书", "dream": "梦境记录",
    "match-astro": "西洋比较盘",
    "astro-transit": "星盘行运",
    "astro-period": "西洋个人行运",
    "astro-daily": "个人每日行运相位",
    "ziwei": "紫微斗数",
    "mbti": "四维性格测验",
    "advanced-astro": "进阶星盘",
    "guide": "页面解读",
}


class ReadingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: ReadingKind
    request_data: dict
    result: dict
    rules_version: str
    snapshot: ReadingSnapshot | None = None
    saved: bool
    note: str
    created_at: datetime

    @computed_field
    @property
    def interpretation_preview(self) -> dict | None:
        if self.kind not in interpretation.READER_KINDS:
            return None
        doc = interpretation.build_document(self.kind, self.result, self.request_data,
                                            self.snapshot.model_dump() if self.snapshot else None,
                                            self.rules_version, reading_id=str(self.id))
        return interpretation.preview(doc)


class ReadingSummary(BaseModel):
    id: UUID
    kind: ReadingKind
    title: str
    summary: str
    saved: bool
    date: str | None
    study_chapter: str | None
    input_source: str | None
    profile_name: str | None
    rules_version: str
    created_at: datetime


class ReadingPage(BaseModel):
    items: list[ReadingSummary]
    next_offset: int | None


class QuestionSituation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stage: Literal["准备中", "进行中", "复盘中"] | None = None
    horizon: Literal["今天", "一周", "一个月"] | None = None
    relationship: Literal["朋友", "同事", "伴侣"] | None = None


class TarotQuestion(BaseModel):
    question: Question = ""
    question_approval: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$", exclude=True)


class TarotInput(TarotQuestion):
    situation: QuestionSituation | None = None
    topic: Literal["love", "career", "relationships", "choices", "self", "daily"] | None = None
    spread_id: TarotSpread = "single"
    selection_method: Literal["manual", "quick", "mixed"] | None = None
    positions: TarotPositions | None = None
    draw_id: UUID | None = None
    choices: tuple[TarotChoice, TarotChoice] | None = None
    choice_criterion: Annotated[str, StringConstraints(strip_whitespace=True, max_length=36)] | None = None

    @model_validator(mode="after")
    def validate_positions(self) -> "TarotInput":
        if (self.choices is not None or self.choice_criterion is not None) and self.spread_id != "choices":
            raise ValueError("选项名称与比较标准用于两难选择牌阵。")
        if self.draw_id is not None and self.positions is None:
            raise ValueError("请选择牌组中的牌。")
        if self.positions is not None and (
            len(set(self.positions)) != len(rules.spreads[self.spread_id]["positions"])
            or len(self.positions) != len(set(self.positions))
        ):
            raise ValueError("请选择对应数量的不同牌背。")
        return self


class TarotRevealInput(TarotQuestion):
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
    topic: OracleTopic = "general"


class QuestionInput(BaseModel):
    question: Question = ""


class BookInput(QuestionInput):
    previous_answer: Annotated[str, StringConstraints(max_length=128)] | None = None
    previous_entry_id: Annotated[str, StringConstraints(max_length=32)] | None = None


class DreamInput(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    mood: Literal["平静", "好奇", "紧张", "欣喜", "困惑"] | None = None
    intent: Literal["record", "review"] | None = None
    topic: Literal["日常", "关系", "工作学习", "反复出现", "其他"] | None = None


class LiuyaoInput(BaseModel):
    situation: QuestionSituation | None = None
    question: Question = ""
    lines: Annotated[list[Literal[6, 7, 8, 9]], Field(min_length=6, max_length=6)] | None = None
    method: Literal["coins", "manual", "mixed"] | None = None
    coins: Annotated[
        list[tuple[Literal[2, 3], Literal[2, 3], Literal[2, 3]] | None], Field(min_length=6, max_length=6)
    ] | None = None
    cast_at: AwareDatetime | None = None
    timezone: Annotated[str, Field(max_length=64)] | None = None
    day_boundary: Literal["midnight", "late_zi"] | None = None
    topic: Topic | None = None

    @model_validator(mode="after")
    def validate_cast(self) -> "LiuyaoInput":
        zone = validate_zone(self.timezone or BEIJING_TIME_ZONE)
        if self.cast_at and not 1901 <= self.cast_at.astimezone(zone).year <= 2099:
            raise ValueError("六爻盘面时间支持 1901 至 2099 年。")
        if self.method == "manual" and self.lines is None:
            raise ValueError("手动录爻需要从初爻到上爻录入六个爻值。")
        if self.coins is not None:
            count = sum(group is not None for group in self.coins)
            expected_method = "coins" if count == 6 else "mixed"
            if (
                not count or self.method != expected_method or self.lines is None
                or any(group is not None and sum(group) != value for group, value in zip(self.coins, self.lines))
            ):
                raise ValueError("请核对三枚铜钱的取值和对应爻值。")
        elif self.method == "mixed":
            raise ValueError("混合起卦需要保留投钱爻的三枚铜钱和手录爻的位置。")
        return self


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


def reading_timezone(timezone: str):
    try:
        return validate_zone(timezone)
    except ValueError as error:
        raise ApiError(422, "invalid_timezone", "请输入有效的 IANA 时区。") from error


def local_date(timezone: str) -> date:
    return utc_now().astimezone(reading_timezone(timezone)).date()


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
    *,
    context: dict | None = None,
    saved: bool = False,
) -> ReadingOut:
    query = select(Reading).where(
        Reading.account_id == account.id, Reading.kind == kind, Reading.idempotency_key == key
    )
    existing = await db.scalar(query)
    if existing is not None:
        return check_replay(existing, request_data)

    proposed_id = uuid4()
    await db.execute(
        insert(Reading)
        .values(
            id=proposed_id,
            account_id=account.id,
            kind=kind,
            idempotency_key=key,
            request_data=request_data,
            result={},
            rules_version=version,
            saved=saved,
        )
        .on_duplicate_key_update(id=Reading.id)
    )
    item = (await db.scalars(query.with_for_update())).one()
    if item.id == proposed_id:
        # The unique row reserves the key until the snapshot commits. A failed calculation rolls it back.
        item.result = calculate()
        item.snapshot = make_snapshot(kind, request_data, item.result, version, context=context)
    result = check_replay(item, request_data)
    await db.commit()
    return result


GUIDE_LABELS = {"fortune": "星座运势", "zodiac-pair": "星座配对", "mansion": "星宿观察"}


class GuideFact(BaseModel):
    label: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=360)]


class GuideInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: Literal["fortune", "zodiac-pair", "mansion"]
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=320)]
    facts: Annotated[list[GuideFact], Field(min_length=1, max_length=8)]


class FortuneGuideInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: Literal["fortune"]
    sign: Sign
    day: date
    period: FortunePeriod = "today"
    timezone: Annotated[str, StringConstraints(max_length=64)] = BEIJING_TIME_ZONE
    revision: Annotated[int | None, Field(ge=1, le=999999)] = None
    content_revision: Annotated[int | None, Field(ge=1)] = None
    platform: Client = "h5"
    content_version: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    stage_key: Literal["upcoming", "opening", "building", "midway", "closing", "past"] | None = None


@router.post("/guide")
async def save_guide(payload: GuideInput | FortuneGuideInput, key: RequestKey, db: DbSession, account: Member) -> ReadingOut:
    source = payload.model_dump(mode="json")
    if isinstance(payload, GuideInput):
        result = {**source, "title": GUIDE_LABELS[payload.subject]}
        return await save_reading(db, account, "guide", key, source, "page-guide-v1", lambda: result)

    existing = await db.scalar(select(Reading).where(
        Reading.account_id == account.id, Reading.kind == "guide", Reading.idempotency_key == key,
    ))
    if existing is not None:
        return check_replay(existing, source)
    data = await load_fortune(db, payload.sign, payload.day, payload.timezone, payload.period,
                              payload.revision, payload.content_revision, payload.platform)
    stage = data.get("stage") or {}
    if (data["availability"] == "missing" or data["content_version"] != payload.content_version
            or stage.get("key") != payload.stage_key):
        raise ApiError(409, "fortune_changed", "本期运势已更新，请重新打开结果后再解读。")
    sections = {part["id"]: part for part in data["sections"]}
    stage_detail = " · ".join(value for value in (stage.get("label"), stage.get("advice")) if value)
    facts = [
        ("太阳星座", rules.zodiac(payload.sign)["name"]),
        ("周期与阶段", f"{data['start_date']} 至 {data['end_date']}" + (" · " + stage_detail if stage_detail else "")),
        ("星历依据", data["basis"]),
        ("本期可以先做", data["action"]),
    ]
    for label, names in (("事业与学业", ("work", "study")), ("感情", ("love", "single", "partner")),
                         ("财运", ("wealth",)), ("健康", ("health",))):
        parts = [sections[name] for name in names if name in sections]
        facts.append((label, "\n".join(part["title"] + "：" + part["content"] for part in parts)))
    result = {
        "subject": "fortune", "title": GUIDE_LABELS["fortune"], "summary": data["summary"][:320],
        "facts": [{"label": label, "value": value[:360]} for label, value in facts if value],
        "reference": {**source, "start_date": data["start_date"].isoformat()},
    }
    return await save_reading(db, account, "guide", key, source, data["content_version"], lambda: result)


@catalog_router.get("/personality/catalog")
def personality_catalog(version: Annotated[str, Query(max_length=32)] = personality.VERSION) -> dict:
    if version not in personality.BANKS:
        raise ApiError(404, "questionnaire_version", "找不到这版题库。")
    return personality.BANKS[version]


@router.post("/mbti")
async def submit_personality(
    payload: personality.PersonalitySubmission, key: RequestKey, db: DbSession, account: Actor,
) -> ReadingOut:
    source = payload.model_dump(mode="json", exclude_none=True)
    context = {}
    if payload.profile_id is not None:
        existing = await db.scalar(select(Reading).where(
            Reading.account_id == account.id, Reading.kind == "mbti", Reading.idempotency_key == key,
        ))
        if existing is not None:
            return check_replay(existing, source)
        profile = await daily_profile(payload.profile_id, db, account)
        context = {"profile_id": str(profile.id), "profile_name": profile.name,
                   "profile_relation": (profile.details or {}).get("relation") or "本人"}
    return await save_reading(
        db, account, "mbti", key, source, payload.version, lambda: personality.score(payload), saved=True, context=context,
    )


@router.put("/{reading_id}/personality-profile")
async def apply_personality_profile(
    reading_id: UUID, request: Request, db: DbSession, account: Member
) -> AccountOut:
    item = await owned_reading(db, account, reading_id)
    pattern = item.result.get("pattern") if item.kind == "mbti" else None
    relation = ((item.snapshot or {}).get("configuration") or {}).get("profile_relation")
    if relation and relation != "本人":
        raise ApiError(422, "personality_profile_subject", "只能将本人答卷写入自己的个人资料。")
    if pattern is None or "X" in pattern:
        raise ApiError(422, "personality_type_undetermined", "请选择一份四维均已确定的测验结果。")
    profile = await db.scalar(
        select(Account).where(Account.id == account.id).execution_options(populate_existing=True).with_for_update()
    )
    profile.details = {**(profile.details or {}), "mbti": pattern, "public_mbti": False}
    await db.commit()
    return account_out(profile, request.app.state.settings)


@catalog_router.get("/zodiac")
async def signs() -> list[dict]:
    return [{**sign, "editorial_version": rules.CATALOG_VERSION} for sign in rules.signs.values()]


@catalog_router.get("/zodiac/{sign}")
async def sign_detail(sign: Sign) -> dict:
    return {**rules.zodiac(sign), "editorial_version": rules.CATALOG_VERSION}


@catalog_router.post("/zodiac/sun")
def sun_sign(payload: SunSignInput) -> dict:
    return build_sun_sign(payload)


@catalog_router.get("/fortune/{sign}")
async def fortune(
    sign: Sign,
    response: Response,
    db: DbSession,
    day: date | None = None,
    timezone: Annotated[str, Query(max_length=64)] = BEIJING_TIME_ZONE,
    period: FortunePeriod = "today",
    revision: Annotated[int | None, Query(ge=1, le=999999)] = None,
    content_revision: Annotated[int | None, Query(ge=1)] = None,
    platform: Client = 'h5',
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return await load_fortune(db, sign, day, timezone, period, revision, content_revision, platform)


async def load_fortune(db: DbSession, sign: Sign, day: date | None, timezone: str, period: FortunePeriod,
                       revision: int | None, content_revision: int | None, platform: Client) -> dict:
    try:
        zone = validate_zone(timezone)
    except ValueError as error:
        raise ApiError(422, "invalid_timezone", "请输入有效的 IANA 时区。") from error
    data = fortune_for(sign, period, day=day, timezone=zone, now=utc_now(),
                       revision=revision if content_revision is None else None)
    if revision is not None and content_revision is None:
        return data
    key = f"{sign}.{data['cycle']}.{data['start_date']}"
    edition = await current_placement(db, 'fortune', key, platform, revision=content_revision)
    if edition is None:
        return unavailable_edition(data) if content_revision is not None else data
    fields = edition.payload
    existing_sections = [section for section in data['sections'] if section['id'] != 'general']
    return {**data, 'availability': 'published', 'content_kind': 'period_editorial', 'source': fields['source'],
            'content_revision': edition.id, 'content_version': f"{data['start_date']}-editorial-{edition.id}",
            'published_at': edition.effective_at, 'summary': fields['text'] or fields['title'], 'action': fields['title'],
            'sections': [{'id': 'general', 'title': '综合', 'content': fields['text'] or fields['title']}, *existing_sections]}


@catalog_router.get("/calendar/day")
def calendar(
    day: date | None = None,
    timezone: Annotated[str, Query(max_length=64)] = BEIJING_TIME_ZONE,
    timeline: bool = False,
) -> dict:
    local_day = local_date(timezone)
    target = day or local_day
    if not 1901 <= target.year <= 2099:
        raise ApiError(422, "unsupported_date", "历法查询范围为 1901 至 2099 年。")
    return calendar_detail(target, validate_zone(timezone), timeline)


@catalog_router.get("/calendar/month")
def astronomical_calendar_month(
    year: Annotated[int, Query(ge=1901, le=2099)],
    month: Annotated[int, Query(ge=1, le=12)],
    timezone: Annotated[str, Query(max_length=64)] = BEIJING_TIME_ZONE,
    timeline: bool = False,
) -> dict:
    try:
        zone = validate_zone(timezone)
    except ValueError as error:
        raise ApiError(422, "invalid_timezone", "请输入有效的 IANA 时区。") from error
    return calendar_month(year, month, zone, timeline)


@catalog_router.get("/calendar/terms")
def astronomical_calendar_terms(
    year: Annotated[int, Query(ge=1901, le=2099)],
    timezone: Annotated[str, Query(max_length=64)] = BEIJING_TIME_ZONE,
) -> dict:
    try:
        zone = validate_zone(timezone)
    except ValueError as error:
        raise ApiError(422, "invalid_timezone", "请输入有效的 IANA 时区。") from error
    return calendar_terms(year, zone)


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
async def reveal_tarot(payload: TarotRevealInput, account: Actor, request: Request) -> dict:
    await review_question(request.app.state, account.id, payload.question, payload.question_approval)
    seed = tarot_seed(account, payload.spread_id, payload.draw_id)
    return rules.draw_tarot(payload.spread_id, payload.positions, seed=seed)["cards"][-1]


@router.post("/tarot/question-check")
async def check_tarot_question(payload: TarotQuestion, account: Actor, request: Request) -> dict:
    return {"approval": await review_question(request.app.state, account.id, payload.question, payload.question_approval)}


@router.post("/tarot")
async def tarot(payload: TarotInput, key: RequestKey, db: DbSession, account: Actor, request: Request) -> ReadingOut:
    request_data = payload.model_dump(mode="json", exclude_none=True)
    if payload.question:
        previous = await db.scalar(select(Reading).where(
            Reading.account_id == account.id, Reading.kind == "tarot", Reading.idempotency_key == key
        ))
        if previous is not None:
            return check_replay(previous, request_data)
        await review_question(request.app.state, account.id, payload.question, payload.question_approval)
    seed = tarot_seed(account, payload.spread_id, payload.draw_id) if payload.draw_id else None

    def calculate():
        result = rules.draw_tarot(payload.spread_id, payload.positions, seed=seed)
        if payload.spread_id == "choices":
            result["choices"] = [label or default for label, default in zip(
                payload.choices or ("", ""), ("选项 A", "选项 B"), strict=True,
            )]
            result["choice_criterion"] = payload.choice_criterion or "一周内的时间投入"
        return {**result, "spread_reading": rules.tarot_thread(result), "action": rules.tarot_action(result)}

    return await save_reading(
        db,
        account,
        "tarot",
        key,
        request_data,
        rules.tarot_catalog["version"],
        calculate,
    )


class DailyParticipation(BaseModel):
    day: date
    timezone: str
    accounts: int


@router.get("/daily-tarot/participation")
async def daily_participation(
    request: Request, response: Response, db: DbSession,
    timezone: Annotated[str, Query(max_length=64)] = BEIJING_TIME_ZONE,
) -> DailyParticipation | None:
    reading_timezone(timezone)
    zone = BEIJING_ZONE
    day = beijing_day(utc_now())
    start = datetime.combine(day, time.min, zone)
    end = datetime.combine(day + timedelta(days=1), time.min, zone)
    settings = request.app.state.settings
    response.headers["Cache-Control"] = "no-store"
    total = await db.scalar(
        select(func.count(Reading.account_id.distinct()))
        .join(Account, Account.id == Reading.account_id)
        .where(Reading.kind == "daily", Reading.created_at >= start, Reading.created_at < end,
               *eligible_accounts(settings))
    )
    if total < settings.participation_min_accounts:
        return None
    return DailyParticipation(day=day, timezone=BEIJING_TIME_ZONE, accounts=total)


@router.get("/daily-tarot")
async def current_daily_tarot(
    response: Response, db: DbSession, account: Actor,
    timezone: Annotated[str, Query(max_length=64)] = BEIJING_TIME_ZONE, day: date | None = None,
) -> ReadingOut | None:
    reading_timezone(timezone)
    today = beijing_day(utc_now())
    target = (day or today).isoformat()
    response.headers["Cache-Control"] = "private, no-store"
    reading = await db.scalar(
        select(Reading).where(
            Reading.account_id == account.id, Reading.kind == "daily", Reading.idempotency_key == target
        )
    )
    return ReadingOut.model_validate(reading) if reading else None


@router.post("/daily-tarot")
async def daily_tarot(
    db: DbSession, account: Actor, timezone: Annotated[str, Query(max_length=64)] = BEIJING_TIME_ZONE,
    day: date | None = None,
) -> ReadingOut:
    reading_timezone(timezone)
    today = beijing_day(utc_now())
    target = (day or today).isoformat()

    def calculate():
        if day is not None and day != today:
            raise ApiError(409, "daily_date_changed", "该日期已结束且未生成日签，请查看今天的日签。")
        result = rules.draw_tarot("single", daily=True)
        return {**result, "daily_text": rules.daily_tarot_text(result["cards"][0])}

    return await save_reading(
        db,
        account,
        "daily",
        target,
        {"date": target},
        rules.tarot_catalog["version"],
        calculate,
        context={"timezone": BEIJING_TIME_ZONE},
    )


@router.post("/oracle")
async def oracle(
    payload: OracleInput, key: RequestKey, db: DbSession, account: Actor
) -> ReadingOut:
    return await save_reading(
        db, account, "oracle", key, payload.model_dump(), ORACLE_VERSION, lambda: draw_oracle(payload.topic)
    )


@router.post("/liuyao")
async def liuyao(
    payload: LiuyaoInput, key: RequestKey, db: DbSession, account: Actor
) -> ReadingOut:
    source = payload.model_dump(mode="json", exclude_none=True)
    # The legacy request stored an explicit null for server-side random lines.
    source["lines"] = payload.lines
    return await save_reading(
        db,
        account,
        "liuyao",
        key,
        source,
        LIUYAO_VERSION,
        lambda: build_liuyao(
            payload.lines, payload.cast_at or utc_now(), validate_zone(payload.timezone or BEIJING_TIME_ZONE),
            day_boundary=payload.day_boundary or "midnight", topic=payload.topic or "general",
            coins=[list(group) if group is not None else None for group in payload.coins] if payload.coins else None,
        ),
    )


@router.get("/liuyao/example")
async def liuyao_example() -> dict:
    # Reuse a modern timestamp with the same 辰月乙卯日 as the 家人之贲 example in 旬空章.
    return build_liuyao(
        [7, 8, 7, 8, 9, 7], datetime.fromisoformat("2024-04-21T12:00:00+08:00"),
        validate_zone("Asia/Shanghai"), topic="money",
    )


@router.get("/examples/liuyao/interpretation")
async def example_liuyao_interpretation() -> dict:
    result = await liuyao_example()
    source = {"method": "manual", "topic": "money", "lines": [line["value"] for line in result["lines"]],
              "question": "一笔共同开支怎样跟进？"}
    return interpretation.build_document("liuyao", result, source, make_snapshot("liuyao", source, result, LIUYAO_VERSION),
                                         LIUYAO_VERSION, reading_id="example:liuyao", audience="example")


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
        birth = BirthInput.from_saved(profile.birth)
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
            "birth_gender": gender,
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
        birth = BirthInput.from_saved(profile.birth)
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


async def synastry_snapshot_input(db: DbSession, account: Account, member: SynastryMember) -> SynastryMember:
    if member.natal_snapshot_id is None:
        return member
    natal = await owned_reading(db, account, member.natal_snapshot_id)
    configuration = (natal.snapshot or {}).get("configuration", {})
    if natal.kind != "astro" or configuration.get("profile_id") != str(member.profile_id) or not configuration.get("birth"):
        raise ApiError(422, "pair_natal_mismatch", "本命快照需要与所选成员档案一致。请改用当前档案或更换快照。")
    saved_fields = ("birth", "latitude", "longitude", "place", "place_source")
    precision = configuration.get("time_precision")
    return SynastryMember.model_validate({
        "profile_id": member.profile_id,
        "natal_snapshot_id": member.natal_snapshot_id,
        "time_precision": precision if precision in ("minute", "second") else None,
        **{field: configuration[field] for field in saved_fields if field in configuration},
    })


@router.post("/match-astro")
async def match_astro(payload: SynastryInput, key: RequestKey, db: DbSession, account: Member) -> ReadingOut:
    source = payload.model_dump(mode="json")
    for member in (source["first"], source["second"]):
        for field in ("birth", "time_precision", "place_source", "natal_snapshot_id"):
            if member.get(field) is None:
                member.pop(field, None)
    existing = await db.scalar(select(Reading).where(
        Reading.account_id == account.id, Reading.kind == "match-astro", Reading.idempotency_key == key,
    ))
    if existing is not None:
        return check_replay(existing, source)
    members = [payload.first.profile_id, payload.second.profile_id]
    profiles = {profile.id: profile for profile in await db.scalars(select(BirthProfile).where(
        BirthProfile.account_id == account.id, BirthProfile.id.in_(members),
    ))}
    if len(profiles) != 2:
        raise ApiError(404, "profile_not_found", "一份或多份出生档案不存在。")
    first = await synastry_snapshot_input(db, account, payload.first)
    second = await synastry_snapshot_input(db, account, payload.second)
    resolved = payload.model_copy(update={"first": first, "second": second})
    return await save_reading(
        db, account, "match-astro", key, source, SYNASTRY_VERSION,
        lambda: build_synastry(profiles[members[0]], profiles[members[1]], resolved),
    )


async def check_astro_profile(payload: AstroInput, db: DbSession, account: Account) -> None:
    if payload.profile_id is not None and not await db.scalar(select(BirthProfile.id).where(
        BirthProfile.id == payload.profile_id, BirthProfile.account_id == account.id,
    )):
        raise ApiError(404, "profile_not_found", "这份出生档案不存在。")


@router.post("/astro/preview")
async def preview_astro(payload: AstroInput, db: DbSession, account: Actor) -> dict:
    await check_astro_profile(payload, db, account)
    return await run_in_threadpool(build_astro, payload)


@router.post("/astro")
async def astro(payload: AstroInput, key: RequestKey, db: DbSession, account: Actor) -> ReadingOut:
    await check_astro_profile(payload, db, account)
    source = payload.model_dump(mode="json")
    if payload.time_precision is None:
        source.pop("time_precision")
    for option in ("node_type", "place", "profile_id", "place_source", "planets_only"):
        if option not in payload.model_fields_set:
            source.pop(option)
    return await save_reading(
        db,
        account,
        "astro",
        key,
        source,
        ASTRO_VERSION,
        lambda: build_astro(payload),
    )


def frozen_advanced_members(reading: Reading) -> dict:
    if reading.kind == "astro":
        configuration = (reading.snapshot or {}).get("configuration", {})
        if not configuration.get("profile_id") or not configuration.get("birth"):
            return {}
        return {configuration["profile_id"]: {
            "name": configuration.get("profile_name") or reading.result.get("place") or "本命档案",
            "birth": configuration["birth"], "place": configuration, "chart": reading.result,
        }}
    if reading.kind in ("match-astro", "advanced-astro"):
        return {member["id"]: {
            **member, "place": (member.get("location") or member["chart"]),
        } for member in reading.result.get("members", [])}
    return {}


async def resolve_advanced_source(db: DbSession, account: Account, payload: AdvancedInput, ids: list[UUID]):
    assert payload.source_reading_id is not None
    stored = await owned_reading(db, account, payload.source_reading_id)
    if stored.kind not in ("astro", "match-astro", "advanced-astro"):
        raise ApiError(422, "advanced_wrong_source", "请选择本命、双人比较或进阶盘快照。")
    frozen = frozen_advanced_members(stored)
    members = []
    profiles = []
    for member_id in ids:
        original = frozen.get(str(member_id))
        if original is None:
            raise ApiError(422, "advanced_source_member_missing", "所选成员不在原快照中，请返回来源选择。")
        place = original["place"]
        precision = original["chart"].get("time_precision")
        members.append(ChartMember(
            profile_id=member_id, birth=original["birth"],
            latitude=place.get("latitude"), longitude=place.get("longitude"), place=place.get("place") or "",
            place_source=place.get("place_source"), time_precision=precision if precision in ("minute", "second") else None,
        ))
        profiles.append(SimpleNamespace(id=member_id, name=original["name"], details={}))
    return payload.model_copy(update={"first": members[0], "second": members[1] if len(members) > 1 else None}), profiles


@router.post("/advanced-astro")
async def advanced_astro(
    payload: AdvancedInput, key: RequestKey, db: DbSession, account: Member,
) -> ReadingOut:
    source = payload.model_dump(mode="json")
    if payload.source_reading_id is None:
        source.pop("source_reading_id")
    for member in (source["first"], source["second"], source.get("location")):
        if member:
            for field in ("birth", "time_precision", "place_source"):
                if member.get(field) is None:
                    member.pop(field, None)
    existing = await db.scalar(select(Reading).where(
        Reading.account_id == account.id, Reading.kind == "advanced-astro",
        Reading.idempotency_key == key,
    ))
    if existing is not None:
        return check_replay(existing, source)
    ids = [payload.first.profile_id]
    if payload.second:
        ids.append(payload.second.profile_id)
    if payload.source_reading_id:
        resolved, ordered = await resolve_advanced_source(db, account, payload, ids)
    else:
        profiles = {item.id: item for item in await db.scalars(select(BirthProfile).where(
            BirthProfile.account_id == account.id, BirthProfile.id.in_(ids),
        ))}
        if len(profiles) != len(ids):
            raise ApiError(404, "profile_not_found", "一份或多份出生档案不存在。")
        resolved, ordered = payload, [profiles[profile_id] for profile_id in ids]
    return await save_reading(
        db, account, "advanced-astro", key, source, ADVANCED_ASTRO_VERSION,
        lambda: build_advanced(resolved, ordered),
    )


@catalog_router.get("/astro/places")
def astro_places(q: Annotated[str, Query(max_length=80)] = "", domestic: bool = False) -> dict:
    return {"version": PLACE_CATALOG_VERSION, "items": search_places(q, domestic)}


@catalog_router.get("/astro/example")
def natal_example() -> dict:
    return build_astro(natal_example_input())


@catalog_router.post("/personal-daily/example")
def personal_day_example(payload: PersonalDayInput) -> dict:
    return example_day(payload)


@router.post("/personal-daily/{profile_id}/preview")
async def personal_day_preview(payload: PersonalDayInput, profile_id: UUID, db: DbSession,
                               account: Member) -> dict:
    profile = await daily_profile(profile_id, db, account)
    day = await run_in_threadpool(profile_day, payload, profile.birth, profile.details or {})
    return {**day, "source_revision": daily_source_revision(profile.name, profile.birth, profile.details or {})}


async def daily_profile(profile_id: UUID, db: DbSession, account: Account) -> BirthProfile:
    profile = await db.scalar(select(BirthProfile).where(
        BirthProfile.id == profile_id, BirthProfile.account_id == account.id,
    ))
    if profile is None:
        raise ApiError(404, "profile_not_found", "出生档案不存在或已删除。")
    return profile


@router.post("/astro-daily")
async def save_daily_event(payload: PersonalDayEventInput, key: RequestKey, db: DbSession,
                           account: Member) -> ReadingOut:
    source = payload.model_dump(mode="json")
    existing = await db.scalar(select(Reading).where(
        Reading.account_id == account.id, Reading.kind == "astro-daily", Reading.idempotency_key == key,
    ))
    if existing is not None:
        return check_replay(existing, source)
    profile = await daily_profile(payload.profile_id, db, account)
    details = profile.details or {}
    if daily_source_revision(profile.name, profile.birth, details) != payload.source_revision:
        raise ApiError(409, "daily_source_changed", "出生档案已更新，请重新读取当天相位。")
    day = await run_in_threadpool(profile_day, payload, profile.birth, details)
    result = daily_event_snapshot(day, payload.selected_event, profile.name)
    return await save_reading(db, account, "astro-daily", key, source, DAILY_ASTRO_VERSION, lambda: result)


period_slots = CapacityLimiter(2)


async def period_subject(payload: PeriodInput, db: DbSession, account: Account) -> tuple[dict, dict]:
    if payload.natal_id:
        reading = await owned_reading(db, account, payload.natal_id)
        if reading.kind != "astro":
            raise ApiError(422, "natal_reference_required", "请选择一份西洋本命盘。")
        config = (reading.snapshot or {}).get("configuration", {})
        revision = sha256(f"{PERIOD_VERSION}:{reading.id}".encode()).hexdigest()
        return reading.result, {"kind": "natal", "id": str(reading.id), "name": reading.result.get("place") or "本命盘",
                                "revision": revision, "profile_id": config.get("profile_id")}
    if not payload.profile_id:
        return natal_example(), {"kind": "sample", "name": "伦敦示例", "revision": ASTRO_VERSION}
    profile = await db.scalar(select(BirthProfile).where(
        BirthProfile.id == payload.profile_id, BirthProfile.account_id == account.id,
    ))
    if not profile:
        raise ApiError(404, "profile_not_found", "出生档案不存在。")
    config, location_basis = profile_natal_input(profile.birth, profile.details)
    revision = sha256(repr((PERIOD_VERSION, config.model_dump_json(), location_basis, profile.name)).encode()).hexdigest()
    try:
        natal = build_astro(config)
    except ApiError as error:
        if error.code not in ("high_latitude_house_system", "invalid_house_geometry"):
            raise
        natal = build_astro(config.model_copy(update={"planets_only": True, "latitude": None,
                                                     "longitude": None, "place_source": None}))
    return natal, {"kind": "profile", "id": str(profile.id), "name": profile.name, "revision": revision,
                   "profile_id": str(profile.id)}


@catalog_router.post("/personal-period/example")
async def personal_period_example(payload: PeriodInput) -> dict:
    subject = {"kind": "sample", "name": "伦敦示例", "revision": ASTRO_VERSION}
    return await to_thread.run_sync(build_period, payload, natal_example(), subject, limiter=period_slots)


@router.post("/astro-period/preview")
async def preview_astro_period(payload: PeriodInput, db: DbSession, account: Actor) -> dict:
    natal, subject = await period_subject(payload, db, account)
    return await to_thread.run_sync(build_period, payload, natal, subject, limiter=period_slots)


@router.post("/astro-period")
async def save_astro_period(payload: PeriodInput, key: RequestKey, db: DbSession, account: Member) -> ReadingOut:
    source = payload.model_dump(mode="json")
    existing = await db.scalar(select(Reading).where(
        Reading.account_id == account.id, Reading.kind == "astro-period", Reading.idempotency_key == key,
    ))
    if existing is not None:
        return check_replay(existing, source)
    if not (payload.profile_id or payload.natal_id):
        raise ApiError(422, "period_source_required", "请使用自己的档案或本命盘保存。")
    natal, subject = await period_subject(payload, db, account)
    if payload.source_revision != subject["revision"]:
        raise ApiError(409, "period_source_changed", "出生资料已更新，请重新读取本期再保存。")
    result = await to_thread.run_sync(build_period, payload, natal, subject, limiter=period_slots)
    return await save_reading(db, account, "astro-period", key, source, PERIOD_VERSION,
                              lambda: result, saved=True)


async def natal_reference(payload: TransitInput, db: DbSession, account: Account) -> Reading | None:
    if payload.natal_id is None:
        return None
    reading = await owned_reading(db, account, payload.natal_id)
    if reading.kind != "astro":
        raise ApiError(422, "natal_reference_required", "请选择一份西洋本命盘作为行运依据。")
    return reading


async def transit_natal(payload: TransitInput, db: DbSession, account: Account):
    if payload.source_transit_id:
        source = await owned_reading(db, account, payload.source_transit_id)
        if source.kind != "astro-transit" or not source.result.get("natal"):
            raise ApiError(422, "natal_reference_required", "请选择一份带本命的行运快照。")
        return source.result["natal"], source.result.get("natal_version")
    if payload.natal_input is not None:
        await check_astro_profile(payload.natal_input, db, account)
    reference = await natal_reference(payload, db, account)
    config = natal_example_input() if payload.sample_natal else payload.natal_input
    if config is not None:
        return await run_in_threadpool(build_astro, config), ASTRO_VERSION
    return (reference.result, reference.rules_version) if reference else (None, None)


@router.post("/astro-transit/preview")
async def preview_transit(payload: TransitInput, db: DbSession, account: Actor) -> dict:
    natal, version = await transit_natal(payload, db, account)
    return await run_in_threadpool(build_transit, payload, natal, version)


@router.post("/astro-transit")
async def transit(payload: TransitInput, key: RequestKey, db: DbSession, account: Actor) -> ReadingOut:
    source = payload.model_dump(mode="json")
    for option in ("natal_input", "sample_natal", "zodiac", "source_transit_id"):
        if option not in payload.model_fields_set:
            source.pop(option)
    natal, version = await transit_natal(payload, db, account)
    return await save_reading(
        db, account, "astro-transit", key, source, TRANSIT_VERSION,
        lambda: build_transit(payload, natal, version),
    )


@router.post("/ziwei")
async def ziwei(payload: ZiweiInput, key: RequestKey, db: DbSession, account: Member) -> ReadingOut:
    profile = await db.scalar(select(BirthProfile).where(
        BirthProfile.id == payload.profile_id, BirthProfile.account_id == account.id,
    ))
    if profile is None:
        raise ApiError(404, "profile_not_found", "这份出生档案不存在。")
    birth = BirthInput.from_saved(profile.birth)
    if birth.birth_time is None or profile.details.get("approximate_time"):
        raise ApiError(422, "ziwei_birth_hour_required", "补充到分钟或秒后才能确定紫微十二宫。")
    gender = payload.gender or {"男": "male", "女": "female"}.get(profile.details.get("gender"))
    if gender not in ("male", "female"):
        raise ApiError(422, "ziwei_gender_required", "请选择排盘用男命或女命，以确定大限走向。")
    source = {**payload.model_dump(mode="json"), "birth": birth.model_dump(mode="json"),
              "gender": gender, "profile_name": profile.name}
    target = local_date(birth.timezone)
    precision = profile.details.get("time_precision")
    if precision not in ("minute", "second"):
        precision = "second" if birth.birth_time.second else "minute"
    return await save_reading(
        db, account, "ziwei", key, source, ZIWEI_VERSION,
        lambda: build_ziwei(
            birth, gender, payload.day_boundary, payload.leap_policy, target, time_precision=precision,
        ) | {"profile_name": profile.name},
    )


@router.get("/ziwei/{reading_id}/periods")
async def ziwei_periods(
    reading_id: UUID, db: DbSession, account: Member,
    year: Annotated[int | None, Query(ge=1901, le=2099)] = None, day: date | None = None,
) -> dict:
    reading = await owned_reading(db, account, reading_id)
    if reading.kind != "ziwei":
        raise ApiError(404, "ziwei_reading_required", "此记录没有紫微斗数运限。")
    if reading.rules_version != ZIWEI_VERSION:
        raise ApiError(409, "ziwei_version_changed", "可回看原盘保存的限运，请重新排盘查看其他年份。")
    if year is not None and day is not None:
        raise ApiError(422, "ziwei_multiple_dates", "请选择流年或具体日期。")
    source = reading.request_data
    birth = BirthInput.from_saved(source["birth"])
    chart, inputs = initial_chart(birth, source["gender"], source["day_boundary"], source["leap_policy"])
    earliest = date.fromisoformat(inputs["effective_date"])
    if year is not None:
        target = first_day(year)
        if target <= earliest < first_day(year + 1):
            target = earliest
    else:
        target = day or max(local_date(birth.timezone), earliest)
    return annual_state(chart, reading.result["palaces"], target, earliest)


@catalog_router.get("/ziwei/example")
def ziwei_example(example: Literal["rat", "ox"] = "rat", year: Annotated[int | None, Query(ge=1984, le=2099)] = None) -> dict:
    birth = BirthInput(year=1984, month=2, day=2, birth_time=time(0, 30) if example == "rat" else time(1, 30))
    return build_ziwei(birth, "male" if example == "rat" else "female", "midnight", "split_after_15",
                       first_day(year) if year else local_date(birth.timezone))


@router.post("/dice")
async def dice(
    payload: QuestionInput, key: RequestKey, db: DbSession, account: Actor
) -> ReadingOut:
    return await save_reading(
        db, account, "dice", key, payload.model_dump(), rules.DICE_VERSION, rules.roll_dice
    )


@router.post("/book")
async def book(payload: BookInput, key: RequestKey, db: DbSession, account: Actor) -> ReadingOut:
    return await save_reading(
        db,
        account,
        "book",
        key,
        payload.model_dump(exclude_none=True),
        rules.BOOK_VERSION,
        lambda: rules.open_book(payload.previous_answer, payload.previous_entry_id),
    )


@router.post("/dream")
async def dream(payload: DreamInput, key: RequestKey, db: DbSession, account: Actor) -> ReadingOut:
    return await save_reading(
        db, account, "dream", key, payload.model_dump(exclude_none=True), dream_rules.VERSION,
        lambda: dream_rules.organize_dream(payload.text, payload.mood, payload.topic),
        saved=payload.intent is not None,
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


@router.get("/summaries")
async def reading_summaries(
    db: DbSession,
    account: Actor,
    kind: ReadingKind | None = None,
    study_chapter: Literal["relations"] | None = None,
    profile_id: UUID | None = None,
    saved: bool | None = None,
    day: date | None = None,
    timezone: Annotated[str, Query(max_length=64)] = BEIJING_TIME_ZONE,
    search: Annotated[str, Query(max_length=120)] = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
) -> ReadingPage:
    base_title = case(READING_TITLES, value=Reading.kind, else_="体验记录")
    title = case(
        (Reading.kind == "tarot", func.concat("塔罗 · ", Reading.result["spread", "name"].as_string())),
        (Reading.kind == "oracle", func.concat("问签 · ", Reading.result["title"].as_string())),
        (Reading.kind == "bazi-study", Reading.result["title"].as_string()),
        (Reading.kind == "advanced-astro", Reading.result["title"].as_string()),
        (Reading.kind == "liuyao", func.concat("六爻 · ", Reading.result["hexagram"].as_string())),
        else_=base_title,
    )
    old_summary = case(
        (Reading.kind.in_(("tarot", "daily")), Reading.result["cards", 0, "name"].as_string()),
        (Reading.kind == "oracle", Reading.result["verse"].as_string()),
        (Reading.kind == "liuyao", Reading.result["hexagram"].as_string()),
        (Reading.kind == "book", Reading.result["answer"].as_string()),
        (Reading.kind == "bazi-study", Reading.result["members", 0, "name"].as_string()),
        (Reading.kind == "match-astro", func.concat(
            Reading.result["members", 0, "name"].as_string(), " × ", Reading.result["members", 1, "name"].as_string()
        )),
        (Reading.kind == "match-bazi", func.concat(
            Reading.result["first", "name"].as_string(), " × ", Reading.result["second", "name"].as_string()
        )),
        else_="",
    )
    title = func.coalesce(title, base_title)
    summary = func.coalesce(Reading.snapshot["summary"].as_string(), old_summary, "")
    summary = case((Reading.kind == "match-astro", func.concat_ws(
        " · ", func.nullif(summary, ""), Reading.result["topic", "label"].as_string()
    )), else_=summary)
    result_date = func.coalesce(
        Reading.request_data["date"].as_string(),
        case((Reading.kind == "astro-daily", Reading.request_data["day"].as_string()), else_=None),
    )
    input_source = Reading.snapshot["input_source"].as_string()
    config = Reading.snapshot["configuration"]
    profile_name = func.coalesce(config["profile_name"].as_string(), config["subject", "name"].as_string())
    query = select(
        Reading.id, Reading.kind, title.label("title"), summary.label("summary"),
        Reading.saved, result_date.label("date"), Reading.result["chapter"].as_string().label("study_chapter"),
        input_source.label("input_source"), profile_name.label("profile_name"),
        Reading.rules_version, Reading.created_at,
    ).where(Reading.account_id == account.id)
    if kind is not None:
        query = query.where(Reading.kind == kind)
    if study_chapter is not None:
        query = query.where(Reading.kind == "bazi-study", Reading.result["chapter"].as_string() == study_chapter)
    if saved is not None:
        query = query.where(Reading.saved == saved)
    if profile_id is not None:
        pid = str(profile_id)
        query = query.where(or_(
            config["profile_id"].as_string() == pid,
            config["subject", "profile_id"].as_string() == pid,
            Reading.request_data["profile_id"].as_string() == pid,
            func.json_search(Reading.request_data, "one", pid, None, "$.members[*].profile_id",
                             "$.members[*]", "$.first.profile_id", "$.second.profile_id").is_not(None),
            func.json_search(Reading.result, "one", pid, None, "$.members[*].profile_id",
                             "$.first.profile_id", "$.second.profile_id").is_not(None),
        ))
    if day is not None:
        try:
            zone = validate_zone(timezone)
            start = datetime.combine(day, time.min, zone)
            end = start + timedelta(days=1)
        except (ValueError, OverflowError) as error:
            raise ApiError(422, "invalid_date_filter", "请选择有效日期与时区。") from error
        query = query.where(or_(
            result_date == day.isoformat(),
            and_(result_date.is_(None), Reading.created_at >= start, Reading.created_at < end),
        ))
    if terms := search.strip():
        query = query.where(or_(*(
            field.contains(terms, autoescape=True) for field in (
                title, summary, profile_name, input_source, Reading.request_data["question"].as_string(),
                func.json_unquote(func.json_extract(Reading.result, "$.members[*].name")),
                Reading.result["birth_city"].as_string(),
            )
        )))
    records = (await db.execute(
        query.order_by(Reading.created_at.desc(), Reading.id.desc()).limit(limit + 1).offset(offset)
    )).mappings().all()
    return ReadingPage(
        items=[ReadingSummary.model_validate(row) for row in records[:limit]],
        next_offset=offset + limit if len(records) > limit and offset + limit <= 10000 else None,
    )


class InterpretationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    situation: QuestionSituation | None = None


@router.get("/examples/star/interpretation")
def example_interpretation() -> dict:
    return interpretation.star_example()


@router.post("/{reading_id}/interpretation")
async def interpret_reading(reading_id: UUID, payload: InterpretationInput, db: DbSession, account: Actor) -> dict:
    item = await db.scalar(select(Reading).where(Reading.id == reading_id, Reading.account_id == account.id).with_for_update())
    if item is None:
        raise ApiError(404, "reading_not_found", "体验记录不存在。")
    if item.kind == "dream":
        raise ApiError(422, "select_dream_clues", "请在梦境整理中勾选本次希望使用的片段。")
    context = (payload.situation.model_dump(exclude_none=True) if payload.situation is not None
               else item.request_data.get("situation") or {})
    key = interpretation.fingerprint(dict(owner=str(account.id), reading=str(item.id), rules=item.rules_version,
        snapshot=(item.snapshot or {}).get("schema_version"), topic=item.request_data.get("topic"),
        version=interpretation.content_version(item.kind), context=context))
    saved = await db.get(ReadingInterpretation, (item.id, key))
    if saved:
        return saved.document
    document = interpretation.build_document(item.kind, item.result, item.request_data, item.snapshot, item.rules_version,
                                            reading_id=str(item.id), context=context, created_at=utc_now().isoformat())
    db.add(ReadingInterpretation(reading_id=item.id, cache_key=key, document=document))
    await db.commit()
    return document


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
