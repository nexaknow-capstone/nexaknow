from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.infrastructure.database import Base


# database representation of conversation history (specification §24:
# Chat_Sessions and Messages; docs/decisions/0024, migration 0008). A
# conversation belongs to one user; its messages cascade away with it
class ChatSessionRecord(Base):
    __tablename__ = "chat_sessions"
    __table_args__ = (Index("ix_chat_sessions_user_id_updated_at", "user_id", "updated_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[str] = mapped_column(String)
    title: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# sources holds [{"number", "document_id", "location", "cited"}] for an
# answer: every document the model was given, the ones it cited marked
# (docs/decisions/0029), never their text. Entries written before "cited"
# existed are read as cited: they hold a grounded answer's cited documents,
# or the documents given to an answer that is not grounded, which is never
# shown with sources. After them come
# {"kind": "inherited", "document_id"} entries: documents behind the earlier
# answers sent to the model with it, never numbered or shown
# (docs/decisions/0030)
class ChatMessageRecord(Base):
    __tablename__ = "chat_messages"

    session_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("chat_sessions.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    speaker: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    grounded: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    sources: Mapped[list] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
