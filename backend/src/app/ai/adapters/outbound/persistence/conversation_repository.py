from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.ai.adapters.outbound.persistence.models import ChatMessageRecord, ChatSessionRecord
from app.ai.domain.conversations import Conversation, Message, SourceRef, Speaker


def _to_conversation(record: ChatSessionRecord) -> Conversation:
    return Conversation(
        id=record.id,
        user_id=record.user_id,
        title=record.title,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _to_message(record: ChatMessageRecord) -> Message:
    return Message(
        position=record.position,
        speaker=Speaker(record.speaker),
        text=record.content,
        grounded=record.grounded,
        sources=tuple(
            SourceRef(int(s["number"]), UUID(s["document_id"]), s.get("location"))
            for s in record.sources
        ),
    )


# implements the ConversationRepository port with SQLAlchemy; it never
# commits, so the caller controls the transaction
class SqlAlchemyConversationRepository:
    def __init__(self, session: Session):
        self._session = session

    def add(self, conversation: Conversation) -> None:
        self._session.add(
            ChatSessionRecord(
                id=conversation.id,
                user_id=conversation.user_id,
                title=conversation.title,
                created_at=conversation.created_at,
                updated_at=conversation.updated_at,
            )
        )
        self._session.flush()

    def get(self, conversation_id: UUID) -> Conversation | None:
        record = self._session.get(ChatSessionRecord, conversation_id)
        return _to_conversation(record) if record else None

    def get_for_update(self, conversation_id: UUID) -> Conversation | None:
        record = self._session.get(ChatSessionRecord, conversation_id, with_for_update=True)
        return _to_conversation(record) if record else None

    def list_for(self, user_id: str, limit: int) -> list[Conversation]:
        query = (
            select(ChatSessionRecord)
            .where(ChatSessionRecord.user_id == user_id)
            .order_by(ChatSessionRecord.updated_at.desc(), ChatSessionRecord.id)
            .limit(limit)
        )
        return [_to_conversation(r) for r in self._session.scalars(query)]

    def messages(self, conversation_id: UUID) -> list[Message]:
        query = (
            select(ChatMessageRecord)
            .where(ChatMessageRecord.session_id == conversation_id)
            .order_by(ChatMessageRecord.position)
        )
        return [_to_message(r) for r in self._session.scalars(query)]

    def append(self, conversation_id: UUID, message: Message, at: datetime) -> None:
        self._session.add(
            ChatMessageRecord(
                session_id=conversation_id,
                position=message.position,
                speaker=message.speaker.value,
                content=message.text,
                grounded=message.grounded,
                sources=[
                    {"number": s.number, "document_id": str(s.document_id), "location": s.location}
                    for s in message.sources
                ],
                created_at=at,
            )
        )
        self._session.execute(
            update(ChatSessionRecord)
            .where(ChatSessionRecord.id == conversation_id)
            .values(updated_at=at)
        )
        self._session.flush()

    def delete(self, conversation_id: UUID) -> None:
        self._session.execute(delete(ChatSessionRecord).where(ChatSessionRecord.id == conversation_id))
