"""Keep an explicitly approved public excerpt separate from private wish details."""
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

from alembic import op

revision = "mysql_0021"
down_revision = "mysql_0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("private_wishes", sa.Column("wall_excerpt", sa.String(120), nullable=True))
    op.add_column("private_wishes", sa.Column("wall_at", DATETIME(fsp=6), nullable=True))
    op.create_index("ix_wish_wall_at", "private_wishes", ["wall_at"])


def downgrade() -> None:
    op.drop_index("ix_wish_wall_at", table_name="private_wishes")
    op.drop_column("private_wishes", "wall_at")
    op.drop_column("private_wishes", "wall_excerpt")
