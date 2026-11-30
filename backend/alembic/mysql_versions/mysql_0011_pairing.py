"""Store invitations, acceptance events and revocable pair snapshots."""

import sqlalchemy as sa
from sqlalchemy.dialects.mysql import DATETIME

from alembic import op

revision = "mysql_0011_pairing"
down_revision = "mysql_0010"
branch_labels = None
depends_on = None

TABLE_OPTIONS = {
    "mysql_engine": "InnoDB",
    "mysql_charset": "utf8mb4",
    "mysql_collate": "utf8mb4_0900_bin",
}


def upgrade() -> None:
    op.create_table(
        "pair_invitations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "sender_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "recipient_id",
            sa.Uuid(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sender_profile_id", sa.Uuid()),
        sa.Column("profile_hash", sa.String(64)),
        sa.Column("create_key", sa.String(72), nullable=False),
        sa.Column("creation_hash", sa.String(64), nullable=False),
        sa.Column("purpose", sa.String(220), nullable=False),
        sa.Column("offered_scope", sa.String(16), nullable=False),
        sa.Column("offered_link", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", DATETIME(fsp=6), nullable=False),
        sa.Column("expires_at", DATETIME(fsp=6), nullable=False),
        sa.UniqueConstraint("sender_id", "create_key", name="uq_pair_invitation_request"),
        **TABLE_OPTIONS,
    )
    op.create_index("ix_pair_invite_sent", "pair_invitations", ["sender_id", "created_at", "id"])
    op.create_index(
        "ix_pair_invite_received", "pair_invitations", ["recipient_id", "created_at", "id"]
    )
    op.create_table(
        "pair_acceptances",
        sa.Column(
            "invitation_id",
            sa.Uuid(),
            sa.ForeignKey("pair_invitations.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("scope", sa.String(16), nullable=False),
        sa.Column("public_link", sa.Boolean(), nullable=False),
        sa.Column("accepted_at", DATETIME(fsp=6), nullable=False),
        sa.Column("revoked_at", DATETIME(fsp=6)),
        **TABLE_OPTIONS,
    )
    op.create_table(
        "pair_snapshots",
        sa.Column(
            "invitation_id",
            sa.Uuid(),
            sa.ForeignKey("pair_acceptances.invitation_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("calculation", sa.JSON(), nullable=False),
        **TABLE_OPTIONS,
    )
    op.create_table(
        "pair_summaries",
        sa.Column(
            "invitation_id",
            sa.Uuid(),
            sa.ForeignKey("pair_snapshots.invitation_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("token", sa.Uuid(), unique=True),
        sa.Column("counts", sa.JSON(), nullable=False),
        **TABLE_OPTIONS,
    )


def downgrade() -> None:
    op.drop_table("pair_summaries")
    op.drop_table("pair_snapshots")
    op.drop_table("pair_acceptances")
    op.drop_table("pair_invitations")
