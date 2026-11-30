"""Store input provenance and evidence with new reading results."""

import sqlalchemy as sa

from alembic import op

revision = "mysql_0002"
down_revision = "mysql_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("readings", sa.Column("snapshot", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("readings", "snapshot")
