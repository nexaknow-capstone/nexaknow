from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.ai.domain.conversations import Conversation, Message
from app.knowledge.application.ports import RetrievedChunk


class ChatUnavailable(Exception):
    pass


# the language model behind an abstraction (specification §7: provider
# abstraction, OpenAI initial). One system message and one user message in,
# the model's text out
class ChatModel(Protocol):
    def complete(self, system: str, user: str, max_tokens: int) -> str: ...


# reranking behind a small abstraction (specification decision 71); the
# initial implementation keeps the hybrid retrieval's fused order
class Reranker(Protocol):
    def rerank(self, question: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]: ...


# conversation storage (decision 48: ChatSession and Messages in
# PostgreSQL). It never commits; the caller controls the transaction
class ConversationRepository(Protocol):
    def add(self, conversation: Conversation) -> None: ...

    # None when it does not exist; ownership is checked by the use cases
    def get(self, conversation_id: UUID) -> Conversation | None: ...

    # locks the conversation until the transaction ends, so two questions
    # in the same conversation cannot take the same message position
    def get_for_update(self, conversation_id: UUID) -> Conversation | None: ...

    # the user's conversations, most recently active first
    def list_for(self, user_id: str, limit: int) -> list[Conversation]: ...

    # in position order
    def messages(self, conversation_id: UUID) -> list[Message]: ...

    def append(self, conversation_id: UUID, message: Message, at: datetime) -> None: ...

    def delete(self, conversation_id: UUID) -> None: ...
