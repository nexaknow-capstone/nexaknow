"""add audit event department

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-30
"""
import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


# matches AuditEventRecord.department (docs/decisions/0035): the actor's
# department when the event was recorded. Additive only: every existing
# event keeps NULL, because its department at the time was never recorded
# and is not inferred or backfilled
def upgrade() -> None:
    op.add_column("audit_events", sa.Column("department", sa.String(), nullable=True))


# destructive for this column only: the departments recorded since 0009 are
# lost, the events themselves stay, so running this in production needs
# manual approval (decision 97)
def downgrade() -> None:
    op.drop_column("audit_events", "department")
