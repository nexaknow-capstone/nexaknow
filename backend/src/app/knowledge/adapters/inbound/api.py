from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_denial, record_success
from app.audit.infrastructure.dependencies import get_audit_log
from app.documents.adapters.inbound.api import NO_STORE, forbidden, get_principal
from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
)
from app.documents.domain.access_policy import ActorRole, Principal
from app.documents.domain.documents import DocumentStatus
from app.knowledge.adapters.outbound.persistence.knowledge_repository import (
    SqlAlchemyKnowledgeRepository,
)
from app.knowledge.application.ports import IndexStatus
from app.knowledge.domain.chunks import IndexState
from app.knowledge.infrastructure.dependencies import embeddings_configured
from app.shared.infrastructure.request_session import get_session

router = APIRouter(prefix="/knowledge", tags=["knowledge"])
REINDEX_ACTION = "knowledge.reindex"


class IndexStatusResponse(BaseModel):
    document_id: UUID
    # queued, indexing, indexed, failed, not_indexable (docs/decisions/0022)
    state: str
    # a fixed code such as embeddings_unavailable; never internal details
    problem: str | None


class KnowledgeStatusResponse(BaseModel):
    # false while no embedding provider is configured: documents stay queued
    provider_configured: bool
    documents: list[IndexStatusResponse]


# the indexing state of the approved documents the caller can see; the
# Documents listing rule decides which ones
@router.get("/status", response_model=KnowledgeStatusResponse)
def get_status(
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[Session, Depends(get_session)],
) -> KnowledgeStatusResponse:
    listed = [
        d for d in SqlAlchemyDocumentRepository(session).list_for(principal)
        if d.status is DocumentStatus.APPROVED
    ]
    states = SqlAlchemyKnowledgeRepository(session).statuses([d.id for d in listed])
    response.headers.update(NO_STORE)
    return KnowledgeStatusResponse(
        provider_configured=embeddings_configured(),
        documents=[
            IndexStatusResponse(
                document_id=d.id,
                state=(states[d.id].state.value if d.id in states else IndexState.QUEUED.value),
                problem=(states[d.id].problem.value if d.id in states and states[d.id].problem else None),
            )
            for d in listed
        ],
    )


# Super Admin queues an approved document for indexing again, for example
# after a provider outage or a reader fix; audited
@router.post("/documents/{document_id}/reindex", response_model=IndexStatusResponse)
def post_reindex(
    document_id: UUID,
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> IndexStatusResponse:
    if principal.role is not ActorRole.SUPER_ADMIN:
        record_denial(audit, principal.user_id, REINDEX_ACTION, str(document_id))
        session.commit()
        raise forbidden("Not allowed")
    document = SqlAlchemyDocumentRepository(session).get(document_id)
    if document is None or document.is_deleted or document.status is not DocumentStatus.APPROVED:
        raise HTTPException(status_code=404, detail="Document not found", headers=NO_STORE)
    repository = SqlAlchemyKnowledgeRepository(session)
    previous = repository.status(document_id)
    repository.set_status(IndexStatus(
        document_id=document_id, state=IndexState.QUEUED, attempts=0, problem=None,
        indexed_at=previous.indexed_at if previous else None,
        chunk_count=previous.chunk_count if previous else 0,
    ))
    record_success(audit, principal.user_id, REINDEX_ACTION, str(document_id))
    session.commit()
    response.headers.update(NO_STORE)
    return IndexStatusResponse(document_id=document_id, state=IndexState.QUEUED.value, problem=None)
