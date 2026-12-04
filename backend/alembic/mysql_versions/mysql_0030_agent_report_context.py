"""Attach a saved report to a role conversation."""
import sqlalchemy as sa

from alembic import op

revision = "mysql_0030_agent_report_context"
down_revision = "mysql_0029_wechat_payment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("report_id", sa.Uuid(), nullable=True))
    op.create_index("ix_conversations_report_id", "conversations", ["report_id"])
    op.create_foreign_key(
        "fk_conversation_report", "conversations", "reading_reports", ["report_id"], ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_conversation_report", "conversations", type_="foreignkey")
    op.drop_index("ix_conversations_report_id", table_name="conversations")
    op.drop_column("conversations", "report_id")
