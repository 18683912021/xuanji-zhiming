"""Keep confirmed clues with the owner's dream conversation."""

import sqlalchemy as sa

from alembic import op

revision = "mysql_0007"
down_revision = "mysql_0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("dream_context", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("conversations", "dream_context")
