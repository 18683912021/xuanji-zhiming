"""Persist private wishes and their selected reference times."""

import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

from alembic import op

revision = "mysql_0010"
down_revision = "mysql_0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "private_wishes",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("creation_hash", sa.String(64), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), nullable=False),
        sa.Column("updated_at", DATETIME(fsp=6), nullable=False),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_0900_bin",
    )
    op.create_index("ix_private_wishes_account_changed", "private_wishes", ["account_id", "updated_at", "id"])


def downgrade() -> None:
    op.drop_table("private_wishes")
