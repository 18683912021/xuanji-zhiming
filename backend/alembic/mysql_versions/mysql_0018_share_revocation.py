"""Retain revocation status for share owners."""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "mysql_0018"
down_revision = "mysql_0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("reading_shares", sa.Column("revoked_at", mysql.DATETIME(fsp=6), nullable=True))


def downgrade() -> None:
    op.drop_column("reading_shares", "revoked_at")
