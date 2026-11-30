"""Add report and birthday shares, journal source status, and account feedback."""

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision = "mysql_0004"
down_revision = "mysql_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("reading_shares", "reading_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column("reading_shares", sa.Column("report_id", sa.Uuid(), nullable=True))
    op.create_index("ix_reading_shares_report_id", "reading_shares", ["report_id"])
    op.create_foreign_key(
        "fk_share_report", "reading_shares", "reading_reports", ["report_id"], ["id"], ondelete="CASCADE"
    )
    op.add_column(
        "journal_entries",
        sa.Column("source_was_linked", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    )
    op.execute(sa.text("UPDATE journal_entries SET source_was_linked = 1 WHERE reading_id IS NOT NULL"))
    op.create_table(
        "account_feedback",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(24), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("platform", sa.String(16), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_0900_bin",
    )
    op.create_index("ix_account_feedback_account_id", "account_feedback", ["account_id"])


def downgrade() -> None:
    op.drop_table("account_feedback")
    op.drop_column("journal_entries", "source_was_linked")
    op.execute(sa.text("DELETE FROM reading_shares WHERE report_id IS NOT NULL OR reading_id IS NULL"))
    op.drop_constraint("fk_share_report", "reading_shares", type_="foreignkey")
    op.drop_index("ix_reading_shares_report_id", "reading_shares")
    op.drop_column("reading_shares", "report_id")
    op.alter_column("reading_shares", "reading_id", existing_type=sa.Uuid(), nullable=False)
