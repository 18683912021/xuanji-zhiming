import json
from pathlib import Path
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StringConstraints

from app.core.errors import ApiError

with Path(__file__).with_name("personality_v1.json").open(encoding="utf-8") as file:
    CATALOG = json.load(file)

VERSION = CATALOG["version"]
BANKS = {VERSION: CATALOG}
Answer = Annotated[StrictInt, Field(ge=0, le=1)]
QuestionId = Annotated[str, StringConstraints(pattern=r"^[a-z]+-[1-9][0-9]?$")]


class PersonalityInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Annotated[str, StringConstraints(min_length=1, max_length=32)]
    order: Annotated[list[QuestionId], Field(min_length=1, max_length=100)]
    answers: Annotated[dict[QuestionId, Answer], Field(min_length=1, max_length=100)]


class PersonalitySubmission(PersonalityInput):
    profile_id: UUID | None = None


def score(payload: PersonalityInput) -> dict:
    bank = BANKS.get(payload.version)
    if bank is None:
        raise ApiError(422, "questionnaire_version", "这版题库暂不可提交，请重新开始新版测验。")
    questions = {item["id"]: item for item in bank["questions"]}
    if (len(payload.order) != len(questions) or set(payload.order) != questions.keys()
            or payload.answers.keys() != questions.keys()):
        raise ApiError(422, "questionnaire_incomplete", "请核对题目清单并答完全部题目。")

    dimensions = {axis["id"]: axis for axis in bank["axes"]}
    totals = {identifier: [0, 0] for identifier in dimensions}
    review = []
    for identifier in payload.order:
        question = questions[identifier]
        choice = payload.answers[identifier]
        side = choice ^ question["reverse"]
        totals[question["axis"]][side] += question["weight"]
        review.append({
            **question, "answer": choice, "award": dimensions[question["axis"]]["right" if side else "left"],
        })

    axes = []
    for axis in bank["axes"]:
        left, right = totals[axis["id"]]
        gap = abs(left - right)
        preference = "X" if left == right else axis["left" if left > right else "right"]
        axes.append({
            **axis, "left_score": left, "right_score": right, "total": left + right,
            "preference": preference, "near_midline": gap <= bank["near_margin"],
        })
    pattern = "".join(axis["preference"] for axis in axes)
    candidates = [
        key for key in bank["types"]
        if all(pole == "X" or pole == letter for pole, letter in zip(pattern, key, strict=True))
    ]
    return {
        "version": payload.version, "near_margin": bank["near_margin"], "pattern": pattern,
        "axes": axes, "review": review, "candidates": candidates,
    }
