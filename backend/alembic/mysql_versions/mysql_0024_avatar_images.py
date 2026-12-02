"""Keep both published image sizes in the same transaction as their avatar version."""
import sqlalchemy as sa

from alembic import op

revision = "mysql_0024"
down_revision = "mysql_0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name in ("image96", "image192"):
        op.add_column("account_avatars", sa.Column(name, sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    for name in ("image192", "image96"):
        op.drop_column("account_avatars", name)
