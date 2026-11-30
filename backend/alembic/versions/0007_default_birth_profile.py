"""Assign each account a single default birth profile."""

import sqlalchemy as sa

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "birth_profiles",
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute("""
        UPDATE birth_profiles AS profiles
        SET is_default = true
        FROM (
            SELECT DISTINCT ON (account_id) id
            FROM birth_profiles
            ORDER BY account_id, created_at, id
        ) AS defaults
        WHERE profiles.id = defaults.id
    """)
    op.create_index(
        "uq_birth_profiles_account_default",
        "birth_profiles",
        ["account_id"],
        unique=True,
        postgresql_where=sa.text("is_default"),
    )


def downgrade() -> None:
    op.drop_index("uq_birth_profiles_account_default", table_name="birth_profiles")
    op.drop_column("birth_profiles", "is_default")
