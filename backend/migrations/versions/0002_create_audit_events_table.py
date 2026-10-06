"""create audit events table

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-05
"""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


# matches AuditEventRecord (docs/decisions/0008); target_id is optional
# because some audited actions, such as a login, have no target
def upgrade() -> None:
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.String(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("outcome", sa.String(), nullable=False),
        sa.Column("target_id", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )


# destructive: dropping the table deletes the audit history, so running
# this in production needs manual approval (decision 97)
def downgrade() -> None:
    op.drop_table("audit_events")
