"""Give reviewed wish excerpts their own public identifier and blessings."""
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

from alembic import op

revision = "mysql_0026_wish_wall"
down_revision = "mysql_0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("community_relations", sa.Column("block_alias", sa.Uuid(), nullable=True))
    op.create_index("ix_community_block_alias", "community_relations", ["actor_id", "block_alias"], unique=True)
    op.create_table(
        "wish_wall_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("wish_id", sa.Uuid(), nullable=False),
        sa.Column("excerpt", sa.String(120), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), nullable=False),
        sa.Column("updated_at", DATETIME(fsp=6), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id", "wish_id"], ["private_wishes.account_id", "private_wishes.id"], ondelete="CASCADE",
        ),
    )
    op.create_index("ix_wish_wall_feed", "wish_wall_entries", ["status", "created_at", "id"])
    op.create_index("ix_wish_wall_history", "wish_wall_entries", ["account_id", "wish_id", "created_at", "id"])
    op.create_table(
        "wish_wall_blessings",
        sa.Column("entry_id", sa.Uuid(), sa.ForeignKey("wish_wall_entries.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
    )
    # These excerpts were already public with the author's explicit consent.
    op.execute("""
        INSERT INTO wish_wall_entries (id, account_id, wish_id, excerpt, status, created_at, updated_at)
        SELECT REPLACE(UUID(), '-', ''), account_id, id, wall_excerpt, 'published', wall_at, wall_at
        FROM private_wishes WHERE wall_at IS NOT NULL AND wall_excerpt IS NOT NULL
    """)


def downgrade() -> None:
    op.execute("""
        UPDATE private_wishes AS wish
        LEFT JOIN wish_wall_entries AS entry
        ON entry.account_id = wish.account_id AND entry.wish_id = wish.id AND entry.status = 'published'
        SET wish.wall_excerpt = entry.excerpt, wish.wall_at = entry.created_at
    """)
    op.drop_table("wish_wall_blessings")
    op.drop_table("wish_wall_entries")
    op.drop_index("ix_community_block_alias", table_name="community_relations")
    op.drop_column("community_relations", "block_alias")
