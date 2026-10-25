from datetime import datetime
from uuid import UUID

from sqlalchemy import Computed, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.knowledge.adapters.outbound.persistence.vector_type import Vector
from app.shared.infrastructure.database import Base

EMBEDDING_DIMENSIONS = 1536


# database representation of the Knowledge module (docs/decisions/0022,
# migration 0006); rows cascade away with their document
class DocumentIndexStateRecord(Base):
    __tablename__ = "document_index_states"

    document_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    state: Mapped[str] = mapped_column(String)
    attempts: Mapped[int] = mapped_column(Integer, server_default="0", default=0)
    problem: Mapped[str | None] = mapped_column(String)
    indexed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    chunk_count: Mapped[int] = mapped_column(Integer, server_default="0", default=0)


class DocumentChunkRecord(Base):
    __tablename__ = "document_chunks"
    __table_args__ = (UniqueConstraint("document_id", "position"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    document_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("documents.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    content_tsv = mapped_column(TSVECTOR, Computed("to_tsvector('simple', content)", persisted=True))
