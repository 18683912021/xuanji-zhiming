"""Add account-owned calendar events with date and profile snapshots."""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "mysql_0005"
down_revision = "mysql_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account_calendar_events",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.PrimaryKeyConstraint("account_id", "id"),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_0900_bin",
    )
    op.create_index("ix_account_calendar_events_recent", "account_calendar_events", ["account_id", "updated_at"])


def downgrade() -> None:
    op.drop_table("account_calendar_events")
