from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utc_now


class VirtualPaymentOrder(Base):
    __tablename__ = "wechat_virtual_payment_orders"
    __table_args__ = (
        Index("ix_wechat_payment_owner_created", "account_id", "created_at"),
        Index("ix_wechat_payment_reconcile", "next_query_at"),
    )

    number: Mapped[str] = mapped_column(String(32), primary_key=True)
    account_id: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id", ondelete="SET NULL"))
    app_id: Mapped[str] = mapped_column(String(32))
    open_id: Mapped[str] = mapped_column(String(128))
    product_id: Mapped[str] = mapped_column(String(64))
    price_fen: Mapped[int]
    paid_fen: Mapped[int | None]
    provider_order_id: Mapped[str | None] = mapped_column(String(128), unique=True)
    state: Mapped[str] = mapped_column(String(12), default="pending")
    credit_entry_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("benefit_quota_entries.id", ondelete="SET NULL"), unique=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    last_query_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    next_query_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
