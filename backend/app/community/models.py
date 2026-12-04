from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, ForeignKey, Index, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, foreign, mapped_column, relationship

from app.accounts.models import AccountAvatar
from app.core.db import Base, UTCDateTime, utc_now


class CommunityProfile(Base):
    __tablename__ = "community_profiles"
    __table_args__ = (
        Index("ix_community_public_birthday", "birthday", "enabled", "suspended"),
        Index("ix_community_public_sign", "sign", "enabled", "suspended"),
    )

    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    avatar_record: Mapped[AccountAvatar | None] = relationship(
        primaryjoin=lambda: CommunityProfile.account_id == foreign(AccountAvatar.account_id),
        viewonly=True, uselist=False, lazy="joined",
    )
    settings: Mapped[dict] = mapped_column(JSON)
    enabled: Mapped[bool] = mapped_column(default=False, server_default=false())
    suspended: Mapped[bool] = mapped_column(default=False, server_default=false())
    birthday: Mapped[str | None] = mapped_column(String(5))
    sign: Mapped[str | None] = mapped_column(String(16))
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class CommunityRelation(Base):
    __tablename__ = "community_relations"
    __table_args__ = (
        Index("ix_community_relation_incoming", "target_id", "kind", "actor_id"),
        Index("ix_community_block_alias", "actor_id", "block_alias", unique=True),
    )

    actor_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    target_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(8), primary_key=True)
    block_alias: Mapped[UUID | None]
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class CommunityPost(Base):
    __tablename__ = "community_posts"
    __table_args__ = (
        Index("ix_community_posts_author", "account_id", "status", "created_at", "id"),
        Index("ix_community_posts_feed", "status", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    body: Mapped[str] = mapped_column(Text)
    original_digest: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class CommunityReaction(Base):
    __tablename__ = "community_reactions"

    post_id: Mapped[UUID] = mapped_column(ForeignKey("community_posts.id", ondelete="CASCADE"), primary_key=True)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True, index=True)


class CommunityReport(Base):
    __tablename__ = "community_reports"
    __table_args__ = (
        UniqueConstraint("reporter_id", "target_kind", "target_id", name="uq_community_report_target"),
        Index("ix_community_report_review", "status", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    reporter_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    target_kind: Mapped[str] = mapped_column(String(8))
    target_id: Mapped[UUID]
    target_account: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    reason: Mapped[str] = mapped_column(String(24))
    details: Mapped[str] = mapped_column(String(320))
    evidence: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16))
    decision: Mapped[str | None] = mapped_column(String(16))
    review_log: Mapped[list | None] = mapped_column(JSON(none_as_null=True))
    reviewer_id: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
