"""add user job title

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-22
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


# matches UserRecord.job_title (docs/decisions/0015): optional profile data,
# so existing users get NULL and keep their role and department unchanged
def upgrade() -> None:
    op.add_column("users", sa.Column("job_title", sa.String(length=100), nullable=True))


# destructive for this column only: every saved job title is lost, so
# running this in production needs manual approval (decision 97)
def downgrade() -> None:
    op.drop_column("users", "job_title")
