from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, ForeignKey, Index, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utc_now


class ChatRoom(Base):
    __tablename__ = "social_chat_rooms"
    __table_args__ = (
        UniqueConstraint("first_id", "second_id", name="uq_social_chat_pair"),
        Index("ix_social_chat_first_time", "first_id", "updated_at", "id"),
        Index("ix_social_chat_second_time", "second_id", "updated_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    first_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    second_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    matching_only: Mapped[bool] = mapped_column(default=False, server_default=false())
    tail: Mapped[int] = mapped_column(BigInteger, default=0)
    first_sent: Mapped[int] = mapped_column(BigInteger, default=0)
    second_sent: Mapped[int] = mapped_column(BigInteger, default=0)
    first_read: Mapped[int] = mapped_column(BigInteger, default=0)
    second_read: Mapped[int] = mapped_column(BigInteger, default=0)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class ChatMessage(Base):
    __tablename__ = "social_chat_messages"
    __table_args__ = (
        UniqueConstraint("room_id", "sequence", name="uq_social_message_order"),
        UniqueConstraint("room_id", "sender_id", "client_id", name="uq_social_message_replay"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    room_id: Mapped[UUID] = mapped_column(ForeignKey("social_chat_rooms.id", ondelete="CASCADE"))
    sender_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    client_id: Mapped[UUID]
    sequence: Mapped[int] = mapped_column(BigInteger)
    kind: Mapped[str] = mapped_column(String(8))
    text: Mapped[str | None] = mapped_column(Text)
    request_hash: Mapped[str] = mapped_column(String(64))
    share_id: Mapped[UUID | None] = mapped_column(ForeignKey("reading_shares.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class InboxEvent(Base):
    __tablename__ = "social_inbox_events"
    __table_args__ = (Index("ix_social_events_owner_category_time", "owner_id", "category", "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    category: Mapped[str] = mapped_column(String(12))
    target_kind: Mapped[str] = mapped_column(String(20))
    target_id: Mapped[UUID]
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(120))
    summary: Mapped[str] = mapped_column(String(240))
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class ChatReport(Base):
    __tablename__ = "social_chat_reports"
    __table_args__ = (UniqueConstraint("reporter_id", "room_id", "subject", name="uq_social_report_subject"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    reporter_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    target_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    room_id: Mapped[UUID] = mapped_column(ForeignKey("social_chat_rooms.id", ondelete="CASCADE"))
    message_id: Mapped[UUID | None] = mapped_column(ForeignKey("social_chat_messages.id", ondelete="SET NULL"))
    subject: Mapped[str] = mapped_column(String(36))
    reason: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="received")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
