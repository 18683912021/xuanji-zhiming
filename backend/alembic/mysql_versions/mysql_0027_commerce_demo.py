"""Store account-scoped simulated orders and preset address selections."""
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

from alembic import op

revision = "mysql_0027_commerce_demo"
down_revision = "mysql_0026_wish_wall"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "commerce_demo_addresses",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("sample", sa.String(16), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), nullable=False),
        sa.UniqueConstraint("account_id", "sample", name="uq_commerce_demo_address_sample"),
        mysql_charset="utf8mb4", mysql_collate="utf8mb4_0900_bin",
    )
    op.create_table(
        "commerce_demo_orders",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("product_id", sa.String(32), nullable=False),
        sa.Column("variant_id", sa.String(32), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("address_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("changes", sa.JSON(), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), nullable=False),
        mysql_charset="utf8mb4", mysql_collate="utf8mb4_0900_bin",
    )
    op.create_index("ix_commerce_demo_order_history", "commerce_demo_orders", ["account_id", "created_at", "id"])


def downgrade() -> None:
    op.drop_table("commerce_demo_orders")
    op.drop_table("commerce_demo_addresses")
