from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

type Role = Literal["astrologer", "tarot", "diviner", "dream", "report"]
type Task = Literal["general", "reading"]


class DreamContext(BaseModel):
    scenes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=600)] = ""
    people: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] = ""
    feelings: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    include_original: bool = False
    include_topic: bool = False


class PrivateRoleProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24)]
    domain: Role
    avatar: Role
    opening: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=180)]
    expertise: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    questions: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=72)]] = Field(default_factory=list, max_length=4)


class PrivateRoleSnapshot(PrivateRoleProfile):
    id: UUID
    version: int = Field(ge=1)


class ConversationInput(BaseModel):
    role: Role
    private_role_id: UUID | None = None
    private_role_version: int | None = Field(default=None, ge=1)
    title: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=96)] | None
    ) = None
    reading_id: UUID | None = None
    report_id: UUID | None = None
    dream_context: DreamContext | None = None


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: Role
    title: str
    reading_id: UUID | None
    report_id: UUID | None
    dream_context: DreamContext | None
    role_snapshot: PrivateRoleSnapshot | None
    created_at: datetime
    updated_at: datetime
    archived: bool = False
    latest_message: str | None = None


class ConversationUpdate(BaseModel):
    title: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=96)] | None
    ) = None
    reading_id: UUID | None = None
    archived: bool | None = None


class TurnInput(BaseModel):
    client_message_id: UUID
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
    task: Task = "general"
    reference_reading_id: UUID | None = None
    reference_report_id: UUID | None = None
    retry: bool = False
    stream_version: Literal[1] | None = None
    after_seq: int = Field(default=0, ge=0, le=3000)
    resume_attempt: UUID | None = None


class Citation(BaseModel):
    id: str
    title: str
    source: str
    version: str
    reading_id: UUID | None = None
    report_id: UUID | None = None
    pointer: str | None = None
    excerpt: str | None = None
    method: str | None = None


class AnswerPoint(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=350)]
    source_ids: list[str] = Field(default_factory=list, max_length=4)


class Answer(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]
    source_ids: list[str] = Field(default_factory=list, max_length=6)
    points: list[AnswerPoint] = Field(default_factory=list, max_length=4)
    follow_up: Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)] | None = (
        None
    )


class Reply(BaseModel):
    text: str
    citations: list[Citation] = Field(default_factory=list)
    points: list[AnswerPoint] = Field(default_factory=list)
    follow_up: str | None = None
    needs_input: bool = False


class TurnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_message_id: UUID
    attempt_id: UUID
    conversation_id: UUID
    question: str
    task: Task
    status: Literal["running", "complete", "failed", "stopped"]
    reference_reading_id: UUID | None = None
    reference_report_id: UUID | None = None
    reply: Reply | None
    partial_text: str = ""
    last_seq: int = 0
    error_code: str | None
    created_at: datetime
    updated_at: datetime


class TurnStop(BaseModel):
    attempt_id: UUID
