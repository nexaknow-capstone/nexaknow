"""add user disabled_at

Revision ID: 0007
Revises: 0006
Create Date: 2026-10-26
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


# matches UserRecord.disabled_at (docs/decisions/0023): NULL means active,
# so every existing user stays active and keeps their role and department
def upgrade() -> None:
    op.add_column("users", sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True))


# destructive for this column only: every disabled user becomes active
# again, so running this in production needs manual approval (decision 97)
def downgrade() -> None:
    op.drop_column("users", "disabled_at")
