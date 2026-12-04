"""Choose a single active ordinary conversation for each account and role."""
import sqlalchemy as sa

from alembic import op

revision = "mysql_0025"
down_revision = "mysql_0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if not sa.inspect(op.get_bind()).has_table("official_agent_rooms"):
        op.create_table(
            "official_agent_rooms",
            sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
            sa.Column("role", sa.String(16), primary_key=True),
            sa.Column("conversation_id", sa.Uuid(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, unique=True),
        )
    op.execute("""
        INSERT INTO official_agent_rooms (account_id, role, conversation_id)
        SELECT ranked.account_id, ranked.role, ranked.room_id
        FROM (
            SELECT c.account_id, c.role, c.id AS room_id,
                   ROW_NUMBER() OVER (
                       PARTITION BY c.account_id, c.role
                       ORDER BY GREATEST(c.created_at, MAX(t.updated_at)) DESC, c.id DESC
                   ) AS room_rank
            FROM conversations c JOIN conversation_turns t ON t.conversation_id = c.id
            WHERE NOT c.archived
              AND c.role IN ('astrologer', 'tarot', 'diviner', 'dream', 'report')
              AND c.role_snapshot IS NULL AND c.reading_id IS NULL AND c.dream_context IS NULL
              AND NOT EXISTS (
                  SELECT 1 FROM conversation_turns old
                  WHERE old.conversation_id = c.id AND old.task = 'reading'
              )
            GROUP BY c.account_id, c.role, c.id, c.created_at
        ) AS ranked
        WHERE ranked.room_rank = 1
          AND NOT EXISTS (
              SELECT 1 FROM official_agent_rooms existing
              WHERE existing.account_id = ranked.account_id AND existing.role = ranked.role
          )
    """)


def downgrade() -> None:
    op.drop_table("official_agent_rooms")
