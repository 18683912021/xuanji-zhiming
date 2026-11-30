from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utc_now


class BenefitAccount(Base):
    __tablename__ = "benefit_accounts"

    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    trial_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    trial_ends_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    invite_code: Mapped[str | None] = mapped_column(String(16), unique=True)


class QuotaEntry(Base):
    __tablename__ = "benefit_quota_entries"
    __table_args__ = (
        UniqueConstraint("account_id", "kind", "operation", name="uq_benefit_quota_operation"),
        Index("ix_benefit_quota_window", "account_id", "day", "kind", "state", "lease_until"),
        Index("ix_benefit_quota_history", "account_id", "updated_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(8))
    operation: Mapped[str] = mapped_column(String(96))
    day: Mapped[date]
    reason: Mapped[str] = mapped_column(String(24))
    state: Mapped[str] = mapped_column(String(12))
    outcome: Mapped[str | None] = mapped_column(String(32))
    attempt_id: Mapped[UUID]
    lease_until: Mapped[datetime] = mapped_column(UTCDateTime())
    accepted_at: Mapped[datetime] = mapped_column(UTCDateTime())
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime())


class StarEntry(Base):
    __tablename__ = "benefit_star_entries"
    __table_args__ = (
        UniqueConstraint("account_id", "kind", "reference", name="uq_benefit_star_event"),
        UniqueConstraint("invitee_id", name="uq_benefit_referral_invitee"),
        Index("ix_benefit_star_history", "account_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16))
    reference: Mapped[str] = mapped_column(String(40))
    invitee_id: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"))
    delta: Mapped[int]
    day: Mapped[date]
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
