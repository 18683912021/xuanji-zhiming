"""Retain community review history and include existing chat reports."""

import sqlalchemy as sa

from alembic import op

revision = "mysql_0019"
down_revision = "mysql_0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("community_reports", sa.Column("review_log", sa.JSON(), nullable=True))
    op.execute(sa.text("""
        INSERT INTO community_reports (
            id, reporter_id, target_kind, target_id, target_account, reason,
            details, evidence, status, created_at, updated_at
        )
        SELECT report.id, report.reporter_id, 'chat', report.id, report.target_id,
            CASE report.reason WHEN 'harassment' THEN '骚扰攻击' WHEN 'spam' THEN '广告或垃圾信息'
                WHEN 'inappropriate' THEN '不当内容' ELSE '其他' END,
            '', JSON_OBJECT('body', message.text, 'message_kind', message.kind),
            'received', report.created_at, report.created_at
        FROM social_chat_reports AS report
        LEFT JOIN social_chat_messages AS message ON message.id = report.message_id
        ON DUPLICATE KEY UPDATE id = community_reports.id
    """))


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM community_reports WHERE target_kind = 'chat'"))
    op.drop_column("community_reports", "review_log")
