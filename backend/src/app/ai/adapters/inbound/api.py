from collections.abc import Callable
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.application.ask_question import CopilotUnavailable, FusedOrderReranker, ask_question
from app.ai.application.ports import ChatModel
from app.ai.domain.answers import InvalidQuestion, MAX_QUESTION_CHARS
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


class SourceResponse(BaseModel):
    number: int
    document_id: UUID
    filename: str
    location: str | None
    excerpt: str


class AnswerResponse(BaseModel):
    answer: str
    # false: no supported answer was found; the text is a refusal
    grounded: bool
    sources: list[SourceResponse]


# a question answered only from documents the caller may see (docs/
# decisions/0022). The caller comes from the verified session; role and
# department are never taken from the request. Limited per user per hour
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
        answer = ask_question(
            principal.user_id, body.question, authorized, source.filenames(authorized),
            SqlAlchemyKnowledgeRepository(session), build_embedder(), model,
            FusedOrderReranker(), audit,
        )
    except InvalidQuestion as error:
        raise HTTPException(status_code=422, detail=str(error), headers=NO_STORE) from None
    except CopilotUnavailable:
        session.commit()
        raise HTTPException(
            status_code=503, detail="The Copilot is temporarily unavailable", headers=NO_STORE
        ) from None
    session.commit()
    response.headers.update(NO_STORE)
    return AnswerResponse(
        answer=answer.text,
        grounded=answer.grounded,
        sources=[SourceResponse(**s.__dict__) for s in answer.sources],
    )
