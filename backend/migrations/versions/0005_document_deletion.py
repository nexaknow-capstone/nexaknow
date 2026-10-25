"""document deletion lifecycle

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-25
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

DELETION_COLUMNS = [
    sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("deleted_by", sa.String(), nullable=True),
    sa.Column("deletion_source", sa.String(), nullable=True),
    sa.Column("delete_reason", sa.String(length=500), nullable=True),
    sa.Column("purge_after", sa.DateTime(timezone=True), nullable=True),
    sa.Column("purge_state", sa.String(), nullable=True),
    sa.Column("purge_requested_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("purge_requested_by", sa.String(), nullable=True),
    sa.Column("purge_reason", sa.String(length=500), nullable=True),
    sa.Column("purge_started_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("purge_attempts", sa.Integer(), server_default="0", nullable=False),
    sa.Column("last_purge_attempt_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("last_purge_error", sa.String(), nullable=True),
]


# matches DocumentRecord and DeletionRequestRecord (docs/decisions/0020).
# Additive only: existing documents get NULL deletion fields (active) and
# zero purge attempts; nothing is rewritten
def upgrade() -> None:
    for column in DELETION_COLUMNS:
        op.add_column("documents", column)
    op.create_check_constraint(
        "ck_documents_deletion_complete",
        "documents",
        "(deleted_at IS NULL) = (deleted_by IS NULL)"
        " AND (deleted_at IS NULL) = (deletion_source IS NULL)"
        " AND (deleted_at IS NULL) = (purge_after IS NULL)"
        " AND (deleted_at IS NULL) = (purge_state IS NULL)",
    )
    op.create_index(
        "ix_documents_purge_after",
        "documents",
        ["purge_after"],
        postgresql_where=sa.text("deleted_at IS NOT NULL"),
    )
    op.create_table(
        "document_deletion_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.String(), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("resolution", sa.String(), nullable=True),
        sa.Column("decided_by", sa.String(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
    )
    # one pending request per document
    op.create_index(
        "ux_deletion_requests_one_pending",
        "document_deletion_requests",
        ["document_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )


# destructive for deletion state: soft-deleted documents become active
# again and all requests are lost; production needs manual approval
# (decision 97)
def downgrade() -> None:
    op.drop_index("ux_deletion_requests_one_pending", table_name="document_deletion_requests")
    op.drop_table("document_deletion_requests")
    op.drop_index("ix_documents_purge_after", table_name="documents")
    op.drop_constraint("ck_documents_deletion_complete", "documents", type_="check")
    for column in reversed(DELETION_COLUMNS):
        op.drop_column("documents", column.name)
