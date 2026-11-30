"""Persist matching consent, choices and mutual contact authorization."""

import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

from alembic import op

revision = "mysql_0014"
down_revision = "mysql_0013"
branch_labels = None
depends_on = None
OPTIONS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_0900_bin"}


def upgrade() -> None:
    op.create_table(
        "matching_preferences",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("birthday_enabled", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("preferred_sign", sa.String(16)),
        sa.Column("updated_at", DATETIME(fsp=6), nullable=False),
        **OPTIONS,
    )
    op.create_table(
        "matching_choices",
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("target_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("mode", sa.String(8), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), nullable=False),
        sa.Column("updated_at", DATETIME(fsp=6), nullable=False),
        sa.Index("ix_matching_incoming", "target_id", "state", "actor_id"),
        **OPTIONS,
    )
    op.create_table(
        "matching_connections",
        sa.Column("first_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("second_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("confirmed_at", DATETIME(fsp=6), nullable=False),
        sa.Column("updated_at", DATETIME(fsp=6), nullable=False),
        sa.Index("ix_matching_second", "second_id", "status"),
        **OPTIONS,
    )
    op.add_column("social_chat_rooms", sa.Column("matching_only", sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    op.drop_column("social_chat_rooms", "matching_only")
    for table in ("matching_connections", "matching_choices", "matching_preferences"):
        op.drop_table(table)
