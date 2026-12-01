"""Store one feedback vote per account and report template version."""

import sqlalchemy as sa

from alembic import op

revision = "mysql_0017"
down_revision = "mysql_0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_readings_kind_created_account", "readings", ["kind", "created_at", "account_id"])
    op.create_table(
        "report_feedback",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("template", sa.String(16), primary_key=True),
        sa.Column("template_version", sa.String(16), primary_key=True),
        sa.Column("report_id", sa.Uuid(), sa.ForeignKey("reading_reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("helpful", sa.Boolean(), nullable=False),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_0900_bin",
    )
    op.create_index("ix_report_feedback_report_id", "report_feedback", ["report_id"])
    op.create_index("ix_report_feedback_template_version", "report_feedback", ["template", "template_version"])


def downgrade() -> None:
    op.drop_table("report_feedback")
    op.drop_index("ix_readings_kind_created_account", table_name="readings")
