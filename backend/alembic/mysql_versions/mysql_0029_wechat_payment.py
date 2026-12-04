"""Store WeChat virtual payment orders and report polish credits."""
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

from alembic import op

revision = "mysql_0029_wechat_payment"
down_revision = "mysql_0028_content_ops"
branch_labels = None
depends_on = None


def upgrade() -> None:
    table = "wechat_virtual_payment_orders"
    op.create_table(
        table,
        sa.Column("number", sa.String(32), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="SET NULL")),
        sa.Column("app_id", sa.String(32), nullable=False),
        sa.Column("open_id", sa.String(128), nullable=False),
        sa.Column("product_id", sa.String(64), nullable=False),
        sa.Column("price_fen", sa.Integer(), nullable=False),
        sa.Column("paid_fen", sa.Integer()),
        sa.Column("provider_order_id", sa.String(128), unique=True),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("credit_entry_id", sa.Uuid(),
                  sa.ForeignKey("benefit_quota_entries.id", ondelete="SET NULL"), unique=True),
        sa.Column("created_at", DATETIME(fsp=6), nullable=False),
        sa.Column("last_query_at", DATETIME(fsp=6)),
        sa.Column("next_query_at", DATETIME(fsp=6)),
        mysql_charset="utf8mb4", mysql_collate="utf8mb4_0900_bin",
    )
    op.create_index("ix_wechat_payment_owner_created", table, ["account_id", "created_at"])
    op.create_index("ix_wechat_payment_reconcile", table, ["next_query_at"])


def downgrade() -> None:
    op.drop_table("wechat_virtual_payment_orders")
