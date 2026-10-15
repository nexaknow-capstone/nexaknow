from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.infrastructure.database import Base


# database representation of a document (docs/decisions/0009, 0010). The
# uploader and reviewer are Clerk user ids stored as text, with no foreign
# key to Identity's users table, so the modules stay independent
class DocumentRecord(Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("storage_key"),)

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
