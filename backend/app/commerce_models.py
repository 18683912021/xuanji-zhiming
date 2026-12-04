from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, UTCDateTime, utc_now

MYSQL_OPTIONS = {"mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_0900_bin"}


class DemoAddress(Base):
    __tablename__ = "commerce_demo_addresses"
    __table_args__ = (UniqueConstraint("account_id", "sample", name="uq_commerce_demo_address_sample"), MYSQL_OPTIONS)

    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    sample: Mapped[str] = mapped_column(String(16))
    is_default: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class DemoOrder(Base):
    __tablename__ = "commerce_demo_orders"
    __table_args__ = (Index("ix_commerce_demo_order_history", "account_id", "created_at", "id"), MYSQL_OPTIONS)

    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    id: Mapped[UUID] = mapped_column(primary_key=True)
    product_id: Mapped[str] = mapped_column(String(32))
    variant_id: Mapped[str] = mapped_column(String(32))
    quantity: Mapped[int]
    address_id: Mapped[UUID]
    status: Mapped[str] = mapped_column(String(16))
    snapshot: Mapped[dict] = mapped_column(JSON)
    changes: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
