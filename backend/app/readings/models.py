from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utc_now


class Reading(Base):
    __tablename__ = "readings"
    __table_args__ = (
        UniqueConstraint("account_id", "kind", "idempotency_key", name="uq_reading_request"),
        Index("ix_readings_account_created", "account_id", "created_at", "id"),
        Index("ix_readings_kind_created_account", "kind", "created_at", "account_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(16))
    idempotency_key: Mapped[str] = mapped_column(String(80))
    request_data: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    snapshot: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    rules_version: Mapped[str] = mapped_column(String(32))
    saved: Mapped[bool] = mapped_column(default=False)
    note: Mapped[str] = mapped_column(Text, default="", server_default=text("('')"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class ReadingInterpretation(Base):
    __tablename__ = "reading_interpretations"

    reading_id: Mapped[UUID] = mapped_column(ForeignKey("readings.id", ondelete="CASCADE"), primary_key=True)
    cache_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    document: Mapped[dict] = mapped_column(JSON)


class ReadingShare(Base):
    __tablename__ = "reading_shares"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    reading_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("readings.id", ondelete="CASCADE"), index=True
    )
    report_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("reading_reports.id", ondelete="CASCADE"), index=True
    )
    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(48))
    summary: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class ReadingReport(Base):
    __tablename__ = "reading_reports"
    __table_args__ = (
        UniqueConstraint("account_id", "request_key", name="uq_report_request"),
        Index("ix_reports_account_created", "account_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    reading_id: Mapped[UUID | None] = mapped_column(ForeignKey("readings.id", ondelete="SET NULL"))
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    request_key: Mapped[str] = mapped_column(String(72))
    template: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(48))
    category: Mapped[str] = mapped_column(String(16))
    source: Mapped[dict] = mapped_column(JSON)
    sections: Mapped[list[dict]] = mapped_column(JSON)
    polish: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class ReportFeedback(Base):
    __tablename__ = "report_feedback"
    __table_args__ = (Index("ix_report_feedback_template_version", "template", "template_version"),)

    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    template: Mapped[str] = mapped_column(String(16), primary_key=True)
    template_version: Mapped[str] = mapped_column(String(16), primary_key=True)
    report_id: Mapped[UUID] = mapped_column(ForeignKey("reading_reports.id", ondelete="CASCADE"), index=True)
    helpful: Mapped[bool]
