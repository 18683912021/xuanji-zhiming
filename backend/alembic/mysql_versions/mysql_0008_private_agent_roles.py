"""Store account roles and immutable conversation role snapshots."""

import sqlalchemy as sa

from alembic import op

revision = "mysql_0008"
down_revision = "mysql_0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "private_agent_roles",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("creation_key", sa.String(72), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("profile", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("account_id", "creation_key", name="uq_private_role_creation"),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_0900_bin",
    )
    op.add_column("conversations", sa.Column("role_snapshot", sa.JSON()))


def downgrade() -> None:
    op.drop_column("conversations", "role_snapshot")
    op.drop_table("private_agent_roles")
