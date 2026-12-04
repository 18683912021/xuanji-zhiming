"""Store editorial revisions and anonymous home task measurements."""
import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

from alembic import op

revision = 'mysql_0028_content_ops'
down_revision = 'mysql_0027_commerce_demo'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'content_revisions',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('channel', sa.String(12), nullable=False),
        sa.Column('content_key', sa.String(80), nullable=False),
        sa.Column('platform', sa.String(12), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=True),
        sa.Column('created_by', sa.Uuid(), sa.ForeignKey('accounts.id', ondelete='SET NULL')),
        sa.Column('publisher', sa.Uuid(), sa.ForeignKey('accounts.id', ondelete='SET NULL')),
        sa.Column('rollback_of', sa.Integer()),
        sa.Column('created_at', DATETIME(fsp=6), nullable=False),
        sa.Column('published_at', DATETIME(fsp=6)),
        sa.Column('effective_at', DATETIME(fsp=6)),
        mysql_charset='utf8mb4', mysql_collate='utf8mb4_0900_bin',
    )
    op.create_index('ix_content_live', 'content_revisions', ['channel', 'content_key', 'platform', 'effective_at'])
    op.create_table(
        'home_task_events',
        sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('journey', sa.Uuid(), nullable=False),
        sa.Column('platform', sa.String(12), nullable=False),
        sa.Column('task', sa.String(12), nullable=False),
        sa.Column('stage', sa.String(16), nullable=False),
        sa.Column('elapsed_ms', sa.Integer(), nullable=False),
        sa.Column('received_at', DATETIME(fsp=6), nullable=False),
        mysql_charset='utf8mb4', mysql_collate='utf8mb4_0900_bin',
    )
    op.create_index('ix_home_task_time', 'home_task_events', ['received_at', 'platform'])


def downgrade() -> None:
    op.drop_table('home_task_events')
    op.drop_table('content_revisions')
