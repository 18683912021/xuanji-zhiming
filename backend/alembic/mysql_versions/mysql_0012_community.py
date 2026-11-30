"""Add account-owned community projections, relationships, posts and reports."""

import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

from alembic import op

revision = "mysql_0012"
down_revision = "mysql_0011_pairing"
branch_labels = None
depends_on = None

OPTIONS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_0900_bin"}


def upgrade() -> None:
    op.create_table(
        "community_profiles",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("settings", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("suspended", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("birthday", sa.String(5)),
        sa.Column("sign", sa.String(16)),
        sa.Column("updated_at", DATETIME(fsp=6), nullable=False),
        sa.Index("ix_community_public_birthday", "birthday", "enabled", "suspended"),
        sa.Index("ix_community_public_sign", "sign", "enabled", "suspended"),
        **OPTIONS,
    )
    op.create_table(
        "community_relations",
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("target_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("kind", sa.String(8), primary_key=True),
        sa.Column("created_at", DATETIME(fsp=6), nullable=False),
        sa.Index("ix_community_relation_incoming", "target_id", "kind", "actor_id"),
        **OPTIONS,
    )
    op.create_table(
        "community_posts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("original_digest", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), nullable=False),
        sa.Column("updated_at", DATETIME(fsp=6), nullable=False),
        sa.Index("ix_community_posts_feed", "status", "created_at", "id"),
        sa.Index("ix_community_posts_author", "account_id", "status", "created_at", "id"),
        **OPTIONS,
    )
    op.create_table(
        "community_reactions",
        sa.Column("post_id", sa.Uuid(), sa.ForeignKey("community_posts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Index("ix_community_reactions_account_id", "account_id"),
        **OPTIONS,
    )
    op.create_table(
        "community_reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("reporter_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_kind", sa.String(8), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("target_account", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reason", sa.String(24), nullable=False),
        sa.Column("details", sa.String(320), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("decision", sa.String(16)),
        sa.Column("reviewer_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="SET NULL")),
        sa.Column("created_at", DATETIME(fsp=6), nullable=False),
        sa.Column("updated_at", DATETIME(fsp=6), nullable=False),
        sa.UniqueConstraint("reporter_id", "target_kind", "target_id", name="uq_community_report_target"),
        sa.Index("ix_community_report_review", "status", "created_at", "id"),
        **OPTIONS,
    )


def downgrade() -> None:
    for table in ("community_reports", "community_reactions", "community_posts", "community_relations", "community_profiles"):
        op.drop_table(table)
