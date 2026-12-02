"""Persist immutable, versioned interpretations beside their original reading."""
import sqlalchemy as sa

from alembic import op

revision = "mysql_0020"
down_revision = "mysql_0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reading_interpretations",
        sa.Column("reading_id", sa.Uuid(), sa.ForeignKey("readings.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("cache_key", sa.String(64), primary_key=True),
        sa.Column("document", sa.JSON(), nullable=False),
        mysql_engine="InnoDB", mysql_charset="utf8mb4", mysql_collate="utf8mb4_0900_bin",
    )


def downgrade() -> None:
    op.drop_table("reading_interpretations")
