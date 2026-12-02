"""Preserve the original community symbol and version account avatar changes."""
import sqlalchemy as sa

from alembic import op

revision = "mysql_0023"
down_revision = "mysql_0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account_avatars",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("asset", sa.String(48), nullable=False),
        sa.Column("legacy_id", sa.String(8), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
    )
    op.create_table(
        "avatar_saves",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("request_id", sa.Uuid(), primary_key=True),
        sa.Column("digest", sa.String(64), nullable=False),
    )
    op.execute("""
        INSERT INTO account_avatars (account_id, kind, asset, legacy_id, version)
        SELECT account_id, 'legacy', settings->>'$.avatar', settings->>'$.avatar', 0
        FROM community_profiles
        WHERE settings->>'$.avatar' IN ('star','moon','sun','seal','lotus')
    """)


def downgrade() -> None:
    op.drop_table("avatar_saves")
    op.drop_table("account_avatars")
