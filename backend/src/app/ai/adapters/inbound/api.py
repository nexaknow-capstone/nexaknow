from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.adapters.outbound.persistence.conversation_repository import (
    SqlAlchemyConversationRepository,
)
from app.ai.application.ask_question import CopilotUnavailable, EvidenceOrderReranker
from app.ai.application.conversations import (
    ConversationNotFound,
    ShownMessage,
    ask_in_conversation,
    delete_conversation,
    list_conversations,
    open_conversation,
)
from app.ai.application.ports import ChatModel
from app.ai.domain.answers import InvalidQuestion, MAX_QUESTION_CHARS
from app.ai.domain.conversations import Speaker
from app.ai.infrastructure.dependencies import (
    build_chat_model,
    copilot_configured,
    questions_per_hour,
)
from app.audit.application.ports import AuditLog
from app.audit.infrastructure.dependencies import get_audit_log
from app.documents.adapters.inbound.api import NO_STORE, get_principal
from app.documents.domain.access_policy import Principal
from app.knowledge.adapters.outbound.documents.documents_source import DocumentsSource
from app.knowledge.adapters.outbound.persistence.knowledge_repository import (
    SqlAlchemyKnowledgeRepository,
)
from app.knowledge.application.ports import EmbeddingProvider
from app.knowledge.infrastructure.dependencies import build_embeddings
from app.shared.infrastructure.rate_limit import SlidingWindowLimiter
from app.shared.infrastructure.request_session import get_session

router = APIRouter(prefix="/ai", tags=["ai"])

_LIMITER: SlidingWindowLimiter | None = None


def get_question_limiter() -> SlidingWindowLimiter:
    global _LIMITER
    if _LIMITER is None:
        _LIMITER = SlidingWindowLimiter(limit=questions_per_hour(), window_seconds=3600)
    return _LIMITER


# tests replace these with deterministic stand-ins
def get_chat_model_builder() -> Callable[[], ChatModel | None]:
    return build_chat_model


def get_embeddings_builder() -> Callable[[], EmbeddingProvider]:
    return build_embeddings


def get_configured() -> Callable[[], bool]:
    return copilot_configured


class StatusResponse(BaseModel):
    configured: bool


# lets the screen say honestly whether the Copilot can answer
@router.get("/status", response_model=StatusResponse)
def get_status(
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    configured: Annotated[Callable[[], bool], Depends(get_configured)],
) -> StatusResponse:
    response.headers.update(NO_STORE)
    return StatusResponse(configured=configured())


class AskRequest(BaseModel):
    question: str = Field(max_length=MAX_QUESTION_CHARS * 2)
    # continue one of the caller's conversations; omitted starts a new one
    conversation_id: UUID | None = None


class SourceResponse(BaseModel):
    number: int
    document_id: UUID
    filename: str
    location: str | None
    excerpt: str


class AnswerResponse(BaseModel):
    conversation_id: UUID
    answer: str
    # false: no supported answer was found; the text is a refusal
    grounded: bool
    sources: list[SourceResponse]
    # "documents": about the organization, grounded in cited sources or a
    # refusal; "general": from general knowledge, not from the documents,
    # never grounded (docs/decisions/0028)
    mode: Literal["documents", "general"]


# a message answered generally or, when it is about the organization, only
# from documents the caller may see (docs/decisions/0022, 0028), in a new or
# one of the caller's own conversations (docs/decisions/0024; someone else's
# is 404). The caller comes from the verified
# session; role and department are never taken from the request. Limited
# per user per hour
@router.post("/ask", response_model=AnswerResponse)
def post_ask(
    body: AskRequest,
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    build_model: Annotated[Callable[[], ChatModel | None], Depends(get_chat_model_builder)],
    build_embedder: Annotated[Callable[[], EmbeddingProvider], Depends(get_embeddings_builder)],
    limiter: Annotated[SlidingWindowLimiter, Depends(get_question_limiter)],
) -> AnswerResponse:
    model = build_model()
    if model is None:
        raise HTTPException(status_code=503, detail="The Copilot is not configured", headers=NO_STORE)
    retry_after = limiter.check(principal.user_id)
    if retry_after:
        raise HTTPException(
            status_code=429, detail="Question limit reached. Try again later.",
            headers={**NO_STORE, "Retry-After": str(int(retry_after))},
        )
    source = DocumentsSource(session)
    authorized = source.retrievable_ids(principal)
    try:
        conversation_id, answer = ask_in_conversation(
            principal.user_id, body.question, body.conversation_id, authorized,
            source.filenames(authorized), SqlAlchemyConversationRepository(session),
            SqlAlchemyKnowledgeRepository(session), build_embedder(), model,
            EvidenceOrderReranker(), audit,
        )
    except InvalidQuestion as error:
        raise HTTPException(status_code=422, detail=str(error), headers=NO_STORE) from None
    except ConversationNotFound:
        # keeps only the audit record of an attempt on someone else's
        session.commit()
        raise HTTPException(
            status_code=404, detail="Conversation not found", headers=NO_STORE
        ) from None
    except CopilotUnavailable:
        session.commit()
        raise HTTPException(
            status_code=503, detail="The Copilot is temporarily unavailable", headers=NO_STORE
        ) from None
    session.commit()
    response.headers.update(NO_STORE)
    return AnswerResponse(
        conversation_id=conversation_id,
        answer=answer.text,
        grounded=answer.grounded,
        # the source's full text is only for checking the reply, never sent
        sources=[
            SourceResponse(
                number=s.number, document_id=s.document_id, filename=s.filename,
                location=s.location, excerpt=s.excerpt,
            )
            for s in answer.sources
        ],
        mode=answer.route.value,
    )


class ConversationSummaryResponse(BaseModel):
    id: UUID
    title: str
    updated_at: datetime


# the caller's own conversations, most recently active first
@router.get("/conversations", response_model=list[ConversationSummaryResponse])
def get_conversations(
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
) -> list[ConversationSummaryResponse]:
    response.headers.update(NO_STORE)
    return [
        ConversationSummaryResponse(id=c.id, title=c.title, updated_at=c.updated_at)
        for c in list_conversations(SqlAlchemyConversationRepository(session), principal.user_id)
    ]


class HistorySourceResponse(BaseModel):
    number: int
    document_id: UUID
    filename: str
    location: str | None


class MessageResponse(BaseModel):
    speaker: str
    # null when hidden: a document behind the answer is one the caller can
    # no longer access (decision 60)
    text: str | None
    hidden: bool
    grounded: bool | None
    sources: list[HistorySourceResponse]
    # assistant messages only, as in AnswerResponse; null for questions
    mode: Literal["documents", "general"] | None


class ConversationResponse(BaseModel):
    id: UUID
    title: str
    messages: list[MessageResponse]


def to_message_response(shown: ShownMessage, filenames: dict[UUID, str]) -> MessageResponse:
    message = shown.message
    if shown.hidden:
        return MessageResponse(
            speaker=message.speaker.value, text=None, hidden=True, grounded=None, sources=[],
            mode="documents",
        )
    if message.speaker is Speaker.USER:
        mode = None
    else:
        mode = "general" if message.is_general_answer else "documents"
    return MessageResponse(
        speaker=message.speaker.value,
        text=message.text,
        hidden=False,
        # a general answer is stored without a grounded flag; it never is
        grounded=False if message.is_general_answer else message.grounded,
        mode=mode,
        # only the documents a grounded answer cites are its sources; the
        # others are kept only to hide the answer once they are revoked
        sources=[] if not message.grounded else [
            HistorySourceResponse(
                number=s.number,
                document_id=s.document_id,
                filename=filenames.get(s.document_id, "Document"),
                location=s.location,
            )
            for s in message.sources
            if s.cited
        ],
    )


# one of the caller's own conversations, checked against what they may
# retrieve now; someone else's is 404 (and the attempt is audited)
@router.get("/conversations/{conversation_id}", response_model=ConversationResponse)
def get_conversation(
    conversation_id: UUID,
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
) -> ConversationResponse:
    source = DocumentsSource(session)
    accessible = source.retrievable_ids(principal)
    try:
        view = open_conversation(
            SqlAlchemyConversationRepository(session), audit, principal.user_id,
            conversation_id, set(accessible),
        )
    except ConversationNotFound:
        session.commit()
        raise HTTPException(
            status_code=404, detail="Conversation not found", headers=NO_STORE
        ) from None
    filenames = source.filenames(accessible)
    response.headers.update(NO_STORE)
    return ConversationResponse(
        id=view.conversation.id,
        title=view.conversation.title,
        messages=[to_message_response(m, filenames) for m in view.messages],
    )


# deletes one of the caller's own conversations and its messages; audited
# (decision 49). Someone else's is 404
@router.delete("/conversations/{conversation_id}", status_code=204)
def remove_conversation(
    conversation_id: UUID,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
) -> Response:
    try:
        delete_conversation(
            SqlAlchemyConversationRepository(session), audit, principal.user_id, conversation_id
        )
    except ConversationNotFound:
        session.commit()
        raise HTTPException(
            status_code=404, detail="Conversation not found", headers=NO_STORE
        ) from None
    session.commit()
    return Response(status_code=204, headers=NO_STORE)
