"""Add account benefits, quota reservations and star-coin records."""

import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

from alembic import op

revision = "mysql_0015"
down_revision = "mysql_0014"
branch_labels = None
depends_on = None
OPTIONS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_0900_bin"}


def upgrade() -> None:
    op.create_table(
        "benefit_accounts",
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("trial_started_at", DATETIME(fsp=6)),
        sa.Column("trial_ends_at", DATETIME(fsp=6)),
        sa.Column("invite_code", sa.String(16), unique=True),
        **OPTIONS,
    )
    op.create_table(
        "benefit_quota_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("operation", sa.String(96), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(24), nullable=False),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("outcome", sa.String(32)),
        sa.Column("attempt_id", sa.Uuid(), nullable=False),
        sa.Column("lease_until", DATETIME(fsp=6), nullable=False),
        sa.Column("accepted_at", DATETIME(fsp=6), nullable=False),
        sa.Column("updated_at", DATETIME(fsp=6), nullable=False),
        sa.UniqueConstraint("account_id", "kind", "operation", name="uq_benefit_quota_operation"),
        sa.Index("ix_benefit_quota_window", "account_id", "day", "kind", "state", "lease_until"),
        sa.Index("ix_benefit_quota_history", "account_id", "updated_at", "id"),
        **OPTIONS,
    )
    op.create_table(
        "benefit_star_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("reference", sa.String(40), nullable=False),
        sa.Column("invitee_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="SET NULL")),
        sa.Column("delta", sa.Integer(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), nullable=False),
        sa.UniqueConstraint("account_id", "kind", "reference", name="uq_benefit_star_event"),
        sa.UniqueConstraint("invitee_id", name="uq_benefit_referral_invitee"),
        sa.Index("ix_benefit_star_history", "account_id", "created_at", "id"),
        **OPTIONS,
    )


def downgrade() -> None:
    for table in ("benefit_star_entries", "benefit_quota_entries", "benefit_accounts"):
        op.drop_table(table)
