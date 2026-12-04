from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

type Sign = Literal["aries", "taurus", "gemini", "cancer", "leo", "virgo", "libra", "scorpio", "sagittarius", "capricorn", "aquarius", "pisces"]
type Avatar = Literal["moon", "star", "sun", "seal", "lotus"]
type Target = Literal["profile", "post"]
type ReportStatus = Literal["received", "reviewing", "resolved", "dismissed"]


class ProfileSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    nickname: Annotated[str, StringConstraints(strip_whitespace=True, max_length=24)] = ""
    avatar: Avatar = "star"
    bio: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    sign: Sign | None = None
    birthday: Annotated[str, StringConstraints(pattern=r"^\d{2}-\d{2}$")] | None = None
    personality: Annotated[str, StringConstraints(pattern=r"^[EI][SN][TF][JP]$")] | None = None
    show_nickname: bool = False
    show_avatar: bool = False
    show_bio: bool = False
    show_sign: bool = False
    show_birthday: bool = False
    show_personality: bool = False
    gender: Literal["女", "男", "其他"] | None = None
    show_gender: bool = False

    @field_validator("birthday")
    @classmethod
    def valid_month_day(cls, value: str | None):
        if value:
            date.fromisoformat("2000-" + value)
        return value


class OwnProfile(ProfileSettings):
    avatar: str = "star"
    account_id: UUID
    suspended: bool = False


class ProfileCard(BaseModel):
    id: UUID
    nickname: str | None = None
    avatar: str | None = None
    bio: str | None = None
    sign: str | None = None
    birthday: str | None = None
    personality: str | None = None
    gender: str | None = None


class PublicProfile(ProfileCard):
    owner: bool = False
    following: bool = False
    following_count: int = 0
    followers_count: int = 0


class PostInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=700)]


class PostOut(BaseModel):
    id: UUID
    author: ProfileCard
    body: str
    status: Literal["pending", "published", "withdrawn", "removed"]
    created_at: datetime
    updated_at: datetime
    owner: bool
    likes: int = 0
    liked: bool = False


class ReportInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_kind: Target
    target_id: UUID
    reason: Literal["骚扰攻击", "广告或垃圾信息", "泄露隐私", "其他"]
    details: Annotated[str, StringConstraints(strip_whitespace=True, max_length=320)] = ""


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    target_kind: Literal["profile", "post", "chat"]
    reason: str
    status: ReportStatus
    decision: Literal["hide", "no_action", "recorded"] | None = None
    created_at: datetime
    updated_at: datetime


class ReviewEvent(BaseModel):
    operator_id: UUID
    action: Literal["review", "hide", "dismiss", "resolve"]
    reason: str
    status: ReportStatus
    result: str
    at: datetime


class ReviewRow(ReportOut):
    target_id: UUID
    evidence: dict
    details: str
    review_log: list[ReviewEvent] | None = None


class ReviewInput(BaseModel):
    action: Literal["review", "hide", "dismiss", "resolve"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)] = ""
