from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utc_now


class PairInvitation(Base):
    __tablename__ = "pair_invitations"
    __table_args__ = (
        UniqueConstraint("sender_id", "create_key", name="uq_pair_invitation_request"),
        Index("ix_pair_invite_sent", "sender_id", "created_at", "id"),
        Index("ix_pair_invite_received", "recipient_id", "created_at", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    sender_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    recipient_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    sender_profile_id: Mapped[UUID | None]
    profile_hash: Mapped[str | None] = mapped_column(String(64))
    create_key: Mapped[str] = mapped_column(String(72))
    creation_hash: Mapped[str] = mapped_column(String(64))
    purpose: Mapped[str] = mapped_column(String(220))
    offered_scope: Mapped[str] = mapped_column(String(16))
    offered_link: Mapped[bool]
    revision: Mapped[int]
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())


class PairAcceptance(Base):
    __tablename__ = "pair_acceptances"
    invitation_id: Mapped[UUID] = mapped_column(
        ForeignKey("pair_invitations.id", ondelete="CASCADE"), primary_key=True
    )
    request_hash: Mapped[str] = mapped_column(String(64))
    scope: Mapped[str] = mapped_column(String(16))
    public_link: Mapped[bool]
    accepted_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class PairSnapshot(Base):
    __tablename__ = "pair_snapshots"
    invitation_id: Mapped[UUID] = mapped_column(
        ForeignKey("pair_acceptances.invitation_id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[str] = mapped_column(String(32))
    calculation: Mapped[dict] = mapped_column(JSON)


class PairSummary(Base):
    __tablename__ = "pair_summaries"

    invitation_id: Mapped[UUID] = mapped_column(
        ForeignKey("pair_snapshots.invitation_id", ondelete="CASCADE"), primary_key=True
    )
    token: Mapped[UUID | None] = mapped_column(unique=True)
    counts: Mapped[list] = mapped_column(JSON)
