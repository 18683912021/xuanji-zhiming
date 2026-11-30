"""Add an archive flag and an account history index for conversations."""

import sqlalchemy as sa

from alembic import op

revision = "mysql_0006"
down_revision = "mysql_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("archived", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.create_index("ix_conversations_account_archive", "conversations", ["account_id", "archived", "updated_at"])


def downgrade() -> None:
    op.drop_index("ix_conversations_account_archive", table_name="conversations")
    op.drop_column("conversations", "archived")
