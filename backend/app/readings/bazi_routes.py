import hashlib
import json
from datetime import datetime
from functools import lru_cache
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Header
from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.accounts.auth import Member
from app.accounts.models import BirthProfile
from app.core.db import DbSession
from app.core.errors import ApiError
from app.readings.bazi import BAZI_VERSION, TERM_ZONE, BirthInput, build_bazi
from app.readings.bazi_study import (
    MAX_RELATION_MEMBERS,
    RELATION_VERSION,
    SCENES,
    VERSION,
    build_study,
    first_birth_instant,
    term_year,
)
from app.readings.models import Reading
from app.readings.router import ReadingOut, check_replay, owned_reading, save_reading

router = APIRouter(tags=["八字运势"])
EXAMPLES = {
    "sample-a": ("小岑", "1990-06-15", "10:30", "male"),
    "sample-b": ("阿禾", "1992-03-08", "14:20", "female"),
    "sample-c": ("小川", "1994-09-23", "08:10", "female"),
}


class StudyInput(BaseModel):
    members: Annotated[list[str], Field(min_length=1, max_length=MAX_RELATION_MEMBERS)]
    chapter: Literal["natal", "decade", "annual", "relations"] = "natal"
    year: Annotated[int, Field(ge=1900, le=2199)] | None = None
    cycle: str | None = None
    scene: str = "日常相处"
    boundary: Literal["midnight", "late", "split"] = "midnight"
    longitudes: dict[str, Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]] = Field(
        default_factory=dict
    )
    calculation_genders: dict[str, Literal["male", "female"]] = Field(default_factory=dict)
    source_id: UUID | None = None

    @field_validator("members", mode="before")
    @classmethod
    def check_maximum_members(cls, members):
        if isinstance(members, list) and len(members) > MAX_RELATION_MEMBERS:
            raise PydanticCustomError("bazi_relation_limit", "最多选择 6 名参与者。")
        return members

    @model_validator(mode="after")
    def validate_selection(self):
        if len(set(self.members)) != len(self.members):
            raise PydanticCustomError("bazi_duplicate_members", "请选择不同的参与者档案。")
        if not self.calculation_genders.keys() <= set(self.members) or (self.source_id and self.calculation_genders):
            raise ValueError("临时排盘口径只适用于本次新盘选中的档案。")
        if (len(self.members) > 1) != (self.chapter == "relations"):
            raise ValueError("关系解读请选择至少两份不同档案，个人解读请选择一人。")
        if self.scene not in SCENES or (
            self.longitudes and set(self.longitudes) != set(self.members)
        ):
            raise ValueError("请核对关系场景与各成员真太阳时经度。")
        return self


@lru_cache(maxsize=128)
def chart_for(birth_json, gender, precision, boundary, longitude):
    birth = BirthInput.model_validate_json(birth_json)
    return {
        **build_bazi(
            birth,
            gender=gender,
            minute_precision=precision == "minute",
            late_zi=boundary == "late",
            split_zi=boundary == "split",
            longitude=longitude,
        ),
        "birth_snapshot": birth.model_dump(mode="json"),
        "pillar_rule_version": BAZI_VERSION,
        "birth_gender": gender,
    }


def member_chart(identifier, name, birth, gender, precision, opts):
    birth = BirthInput.from_saved(birth)
    if precision in ("unknown", "approximate"):
        birth = birth.model_copy(update={"birth_time": None, "fold": None})
    if precision is None:
        precision = "minute" if birth.birth_time and birth.birth_time.second == 0 else "second"
    chart = chart_for(
        birth.model_dump_json(), gender, precision, opts.boundary, opts.longitudes.get(identifier)
    )
    return {"id": identifier, "name": name, "chart": chart}


@router.post("/bazi/example")
def example(opts: StudyInput):
    members = []
    for key in opts.members:
        if key not in EXAMPLES:
            raise ApiError(422, "invalid_example", "请选择示例中的成员。")
        name, day, clock, gender = EXAMPLES[key]
        y, m, d = map(int, day.split("-"))
        members.append(
            member_chart(
                key, name, dict(year=y, month=m, day=d, birth_time=clock, timezone="Asia/Shanghai"), gender, "minute", opts
            )
        )
    return build_study(
        members,
        opts.chapter,
        opts.year,
        opts.cycle,
        opts.scene,
        datetime.now(TERM_ZONE).replace(tzinfo=None),
    )


@router.post("/readings/bazi-study")
async def study(
    opts: StudyInput, db: DbSession, account: Member,
    key: Annotated[str | None, Header(alias="Idempotency-Key", min_length=1, max_length=72)] = None,
) -> ReadingOut:
    year = opts.year if opts.chapter == "annual" else None
    cycle = opts.cycle if opts.chapter == "decade" else None
    scene = opts.scene if len(opts.members) > 1 else "日常相处"
    source = {
        "members": opts.members,
        "chapter": opts.chapter,
        "scene": scene,
        "year": year,
        "cycle": cycle,
        "source_id": str(opts.source_id) if opts.source_id else None,
        "boundary": opts.boundary,
        "longitudes": opts.longitudes,
    }
    if opts.calculation_genders:
        source["calculation_genders"] = opts.calculation_genders
    previous = None
    if key is not None:
        previous = await db.scalar(
            select(Reading).where(
                Reading.account_id == account.id, Reading.kind == "bazi-study",
                Reading.idempotency_key == key,
            )
        )
        if previous is not None and (not opts.source_id or previous.request_data == source):
            return check_replay(previous, source)
    if opts.source_id:
        original = await owned_reading(db, account, opts.source_id)
        if original.kind != "bazi-study":
            raise ApiError(422, "wrong_snapshot", "请选择八字解读记录。")
        lookup = {m["id"]: m for m in original.result["members"]}
        if not set(opts.members) <= lookup.keys():
            raise ApiError(404, "profile_not_found", "成员不在这份历史快照中。")
        members = [lookup[k] for k in opts.members]
        chart = members[0]["chart"]
        source["boundary"] = (
            "late" if chart["day_boundary"] == "local_23"
            else "split" if chart.get("hour_stem_basis") == "split_zi" else "midnight"
        )
        source["longitudes"] = {
            member["id"]: member["chart"]["longitude"]
            for member in members if member["chart"].get("longitude") is not None
        }
        if previous is not None:
            return check_replay(previous, source)
    else:
        try:
            ids = [UUID(k) for k in opts.members]
        except ValueError as exc:
            raise ApiError(422, "invalid_member", "档案编号无效。") from exc
        rows = await db.scalars(
            select(BirthProfile).where(
                BirthProfile.account_id == account.id, BirthProfile.id.in_(ids)
            )
        )
        lookup = {str(row.id): row for row in rows}
        if not set(opts.members) <= lookup.keys():
            raise ApiError(404, "profile_not_found", "一份或多份档案不可用。")
        members = []
        for k in opts.members:
            row = lookup[k]
            profile_gender = row.details.get("gender") or "暂不填写"
            gender = opts.calculation_genders.get(k) or {"男": "male", "女": "female"}.get(profile_gender)
            approximate = row.details.get("approximate_time")
            precision = "approximate" if approximate else row.details.get("time_precision")
            member = await run_in_threadpool(
                member_chart, k, row.name, row.birth, gender, precision, opts
            )
            member["profile_time_precision"] = precision or member["chart"]["time_precision"]
            if approximate:
                member["approximate_time"] = approximate
            member["chart"] = {**member["chart"], "birth_city": row.details.get("city")}
            member["profile_gender"] = profile_gender
            member["gender_source"] = "this_reading" if k in opts.calculation_genders else "profile" if gender else "unspecified"
            if k in opts.longitudes and opts.longitudes[k] == row.details.get("longitude"):
                member["chart"]["place_source"] = row.details.get("place_source")
            members.append(member)
    now = datetime.now(TERM_ZONE).replace(tzinfo=None)
    # Include the active interval, rather than the request timestamp, in reusable snapshot keys.
    active = next(
        (
            p["start"]
            for p in members[0]["chart"]["major_cycles"].get("periods", [])
            if p["start"] <= str(now) < p["end"]
        ),
        None,
    )
    version = RELATION_VERSION if opts.chapter == "relations" else VERSION
    current_year = term_year(now)
    if key is None and opts.chapter != "relations":
        chart = members[0]["chart"]
        if opts.chapter == "annual" and year is None:
            year = max(current_year, term_year(first_birth_instant(chart)))
        if opts.chapter == "decade" and cycle is None:
            cycle = active
        source = {**source, "year": year, "cycle": cycle}
    reads_current_stage = opts.chapter == "decade" or (opts.chapter == "annual" and year == current_year)
    data = [
        version,
        members,
        source,
        current_year if opts.chapter == "annual" else None,
        active if reads_current_stage else None,
    ]
    if reads_current_stage:
        data.append(now >= first_birth_instant(members[0]["chart"]))
    snapshot_key = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return await save_reading(
        db,
        account,
        "bazi-study",
        key or snapshot_key,
        source,
        version,
        lambda: build_study(members, opts.chapter, year, cycle, scene, now),
        context={"source_reading_id": source["source_id"]},
    )
