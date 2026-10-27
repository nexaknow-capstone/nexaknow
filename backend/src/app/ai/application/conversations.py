from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.ai.application.ask_question import ask_question
from app.ai.application.general_answer import answer_generally
from app.ai.application.ports import ChatModel, ConversationRepository, Reranker
from app.ai.domain.answers import Answer, check_question
from app.ai.domain.conversations import (
    MAX_LISTED_CONVERSATIONS,
    Conversation,
    Message,
    SourceRef,
    Speaker,
    general_history,
    history_for_model,
    title_from,
)
from app.ai.domain.intent import Route, route
from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_denial, record_success
from app.knowledge.application.ports import EmbeddingProvider, KnowledgeRepository

DELETE_ACTION = "ai.conversation_delete"
READ_ACTION = "ai.conversation_read"


# also raised for someone else's conversation, so its existence never leaks
class ConversationNotFound(Exception):
    pass


@dataclass(frozen=True)
class ShownMessage:
    message: Message
    # true when the answer cited a document the reader may no longer see:
    # its text and sources are withheld (decision 60)
    hidden: bool


@dataclass(frozen=True)
class ConversationView:
    conversation: Conversation
    messages: list[ShownMessage]


# loads the caller's own conversation; anyone else's is refused as not
# found, and the attempt is audited
def _own(
    conversations: ConversationRepository,
    audit: AuditLog,
    actor_id: str,
    conversation_id: UUID,
    action: str,
    lock: bool = False,
) -> Conversation:
    found = (
        conversations.get_for_update(conversation_id) if lock else conversations.get(conversation_id)
    )
    if found is None:
        raise ConversationNotFound()
    if found.user_id != actor_id:
        record_denial(audit, actor_id, action, str(conversation_id))
        raise ConversationNotFound()
    return found


# the caller's conversations, most recently active first (decision 48).
# Only titles and dates; nothing is audited
def list_conversations(conversations: ConversationRepository, actor_id: str) -> list[Conversation]:
    return conversations.list_for(actor_id, MAX_LISTED_CONVERSATIONS)


# reopens one of the caller's conversations. accessible is what the caller
# may retrieve now (the Documents listing rule): an answer that cited
# anything else is shown as hidden, without its text or sources
def open_conversation(
    conversations: ConversationRepository,
    audit: AuditLog,
    actor_id: str,
    conversation_id: UUID,
    accessible: set[UUID],
) -> ConversationView:
    conversation = _own(conversations, audit, actor_id, conversation_id, READ_ACTION)
    return ConversationView(
        conversation,
        [
            ShownMessage(m, hidden=not m.visible_to(accessible))
            for m in conversations.messages(conversation_id)
        ],
    )


# the caller deletes one of their conversations and all its messages
# (decision 49: deletion is audited). Nothing is committed here
def delete_conversation(
    conversations: ConversationRepository,
    audit: AuditLog,
    actor_id: str,
    conversation_id: UUID,
) -> None:
    _own(conversations, audit, actor_id, conversation_id, DELETE_ACTION, lock=True)
    conversations.delete(conversation_id)
    record_success(audit, actor_id, DELETE_ACTION, str(conversation_id))


# asks a question in a new conversation (conversation_id None) or continues
# one of the caller's own. Each message is routed (docs/decisions/0026): a
# general message is answered by the chat model alone, with no retrieval and
# no document answers in its history (general_history); a message about the
# organization takes the document path, even if it also asks something
# general. The document path's earlier turns go to the model only if the
# caller may still see them (history_for_model), so a revoked document's
# content is never sent again. The question and the answer are stored only
# after the Copilot answers (a refusal is an answer); if it is unavailable,
# nothing is stored. Nothing is committed here
def ask_in_conversation(
    actor_id: str,
    question: str,
    conversation_id: UUID | None,
    authorized_ids: list[UUID],
    filenames: dict[UUID, str],
    conversations: ConversationRepository,
    knowledge: KnowledgeRepository,
    embeddings: EmbeddingProvider,
    model: ChatModel,
    reranker: Reranker,
    audit: AuditLog,
) -> tuple[UUID, Answer]:
    clean = check_question(question)
    now = datetime.now(UTC)
    if conversation_id is None:
        conversation = Conversation(uuid4(), actor_id, title_from(clean), now, now)
        earlier: list[Message] = []
    else:
        conversation = _own(conversations, audit, actor_id, conversation_id, READ_ACTION, lock=True)
        earlier = conversations.messages(conversation.id)

    if route(clean, _last_route(earlier)) is Route.GENERAL:
        answer = answer_generally(actor_id, clean, model, audit, history=general_history(earlier))
    else:
        answer = ask_question(
            actor_id, clean, authorized_ids, filenames, knowledge, embeddings, model, reranker,
            audit, history=history_for_model(earlier, set(authorized_ids)),
        )

    if conversation_id is None:
        conversations.add(conversation)
    position = earlier[-1].position + 1 if earlier else 0
    conversations.append(conversation.id, Message(position, Speaker.USER, clean), now)
    conversations.append(
        conversation.id,
        Message(
            position + 1,
            Speaker.ASSISTANT,
            answer.text,
            # None marks a general answer when the conversation is reopened
            grounded=None if answer.route is Route.GENERAL else answer.grounded,
            sources=tuple(SourceRef(s.number, s.document_id, s.location) for s in answer.sources),
        ),
        now,
    )
    return conversation.id, answer


# the path of the conversation's last answer, so a short follow-up stays in
# the same kind of conversation (docs/decisions/0026)
def _last_route(earlier: list[Message]) -> Route | None:
    for message in reversed(earlier):
        if message.speaker is Speaker.ASSISTANT:
            return Route.GENERAL if message.is_general_answer else Route.DOCUMENTS
    return None
