"""Add account-owned favorites keyed by category and canonical target."""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "mysql_0003"
down_revision = "mysql_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account_favorites",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(12), nullable=False),
        sa.Column("target_id", sa.String(96), nullable=False),
        sa.Column("target", sa.JSON(), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("updated_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.PrimaryKeyConstraint("account_id", "category", "target_id"),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_0900_bin",
    )
    op.create_index("ix_account_favorites_recent", "account_favorites", ["account_id", "active", "updated_at"])


def downgrade() -> None:
    op.drop_table("account_favorites")
