"""Persist visible answer segments for reconnecting subscribers."""
import sqlalchemy as sa

from alembic import op

revision = "mysql_0022"
down_revision = "mysql_0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversation_turns", sa.Column("stream_chunks", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("conversation_turns", "stream_chunks")
