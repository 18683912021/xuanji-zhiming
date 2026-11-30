"""Store optional evidence-linked report notes separately from the base report."""

import sqlalchemy as sa

from alembic import op

revision = "mysql_0009"
down_revision = "mysql_0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("reading_reports", sa.Column("polish", sa.JSON()))


def downgrade() -> None:
    op.drop_column("reading_reports", "polish")
