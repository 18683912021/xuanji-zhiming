"""Add account-scoped private chats, blocks, inbox entries and chat reports."""

import sqlalchemy as sa

from alembic import op

revision = "mysql_0013"
down_revision = "mysql_0012"
branch_labels = None
depends_on = None


def account_column(name: str, *, primary: bool = False, nullable: bool = False):
    return sa.Column(name, sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"),
                     primary_key=primary, nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "social_chat_rooms",
        sa.Column("id", sa.Uuid(), primary_key=True), account_column("first_id"), account_column("second_id"),
        *(sa.Column(name, sa.BigInteger(), nullable=False)
          for name in ("tail", "first_sent", "second_sent", "first_read", "second_read")),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("first_id", "second_id", name="uq_social_chat_pair"),
    )
    for side in ("first", "second"):
        op.create_index(f"ix_social_chat_{side}_time", "social_chat_rooms", [f"{side}_id", "updated_at", "id"])
    op.create_table(
        "social_chat_messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("room_id", sa.Uuid(), sa.ForeignKey("social_chat_rooms.id", ondelete="CASCADE"), nullable=False),
        account_column("sender_id"), sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("sequence", sa.BigInteger(), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False), sa.Column("text", sa.Text(), nullable=True),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("share_id", sa.Uuid(), sa.ForeignKey("reading_shares.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("room_id", "sequence", name="uq_social_message_order"),
        sa.UniqueConstraint("room_id", "sender_id", "client_id", name="uq_social_message_replay"),
    )
    op.create_table(
        "social_inbox_events",
        sa.Column("id", sa.Uuid(), primary_key=True), account_column("owner_id"),
        sa.Column("category", sa.String(12), nullable=False),
        sa.Column("target_kind", sa.String(20), nullable=False), sa.Column("target_id", sa.Uuid(), nullable=False),
        account_column("actor_id", nullable=True),
        sa.Column("title", sa.String(120), nullable=False), sa.Column("summary", sa.String(240), nullable=False),
        sa.Column("read_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_social_events_owner_category_time", "social_inbox_events", ["owner_id", "category", "created_at", "id"])
    op.create_table(
        "social_chat_reports",
        sa.Column("id", sa.Uuid(), primary_key=True), account_column("reporter_id"), account_column("target_id"),
        sa.Column("room_id", sa.Uuid(), sa.ForeignKey("social_chat_rooms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("message_id", sa.Uuid(), sa.ForeignKey("social_chat_messages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("subject", sa.String(36), nullable=False),
        sa.Column("reason", sa.String(16), nullable=False), sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("reporter_id", "room_id", "subject", name="uq_social_report_subject"),
    )


def downgrade() -> None:
    for name in ("social_chat_reports", "social_inbox_events", "social_chat_messages", "social_chat_rooms"):
        op.drop_table(name)
