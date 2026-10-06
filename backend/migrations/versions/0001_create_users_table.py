"""create users table

Revision ID: 0001
Revises:
Create Date: 2026-10-05
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


# matches UserRecord (docs/decisions/0003): every column is required and
# id is the primary key
def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("department", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


# destructive: dropping the table deletes all users, so running this in
# production needs manual approval (decision 97)
def downgrade() -> None:
    op.drop_table("users")
