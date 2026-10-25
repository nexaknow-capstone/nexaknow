from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.infrastructure.database import Base


# database representation of a document (docs/decisions/0009, 0010). The
# uploader and reviewer are Clerk user ids stored as text, with no foreign
# key to Identity's users table, so the modules stay independent
class DocumentRecord(Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("storage_key"),
        CheckConstraint(
            "(deleted_at IS NULL) = (deleted_by IS NULL)"
            " AND (deleted_at IS NULL) = (deletion_source IS NULL)"
            " AND (deleted_at IS NULL) = (purge_after IS NULL)"
            " AND (deleted_at IS NULL) = (purge_state IS NULL)",
            name="ck_documents_deletion_complete",
        ),
        Index(
            "ix_documents_purge_after", "purge_after",
            postgresql_where=text("deleted_at IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    filename: Mapped[str] = mapped_column(String)
    content_type: Mapped[str] = mapped_column(String)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String)
    owning_department: Mapped[str] = mapped_column(String)
    uploaded_by: Mapped[str] = mapped_column(String)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String)
    reviewed_by: Mapped[str | None] = mapped_column(String)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # deletion lifecycle (docs/decisions/0020, migration 0005); all NULL while
    # the document is active
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_by: Mapped[str | None] = mapped_column(String)
    deletion_source: Mapped[str | None] = mapped_column(String)
    delete_reason: Mapped[str | None] = mapped_column(String(500))
    purge_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    purge_state: Mapped[str | None] = mapped_column(String)
    purge_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    purge_requested_by: Mapped[str | None] = mapped_column(String)
    purge_reason: Mapped[str | None] = mapped_column(String(500))
    purge_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    purge_attempts: Mapped[int] = mapped_column(Integer, server_default="0", default=0)
    last_purge_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_purge_error: Mapped[str | None] = mapped_column(String)

    # rules are owned by their document: replacing the list deletes the old
    # rows, and they are always loaded in their original order
    access_rules: Mapped[list["DocumentAccessRuleRecord"]] = relationship(
        cascade="all, delete-orphan",
        order_by="DocumentAccessRuleRecord.position",
        lazy="selectin",
    )


class DocumentAccessRuleRecord(Base):
    __tablename__ = "document_access_rules"

    document_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    effect: Mapped[str] = mapped_column(String)
    subject_type: Mapped[str] = mapped_column(String)
    subject_value: Mapped[str] = mapped_column(String)


# a Manager's deletion request (docs/decisions/0020); removed with its
# document by the database cascade when the document is purged
class DeletionRequestRecord(Base):
    __tablename__ = "document_deletion_requests"
    __table_args__ = (
        Index(
            "ux_deletion_requests_one_pending", "document_id", unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    document_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("documents.id", ondelete="CASCADE")
    )
    requested_by: Mapped[str] = mapped_column(String)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String)
    resolution: Mapped[str | None] = mapped_column(String)
    decided_by: Mapped[str | None] = mapped_column(String)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
