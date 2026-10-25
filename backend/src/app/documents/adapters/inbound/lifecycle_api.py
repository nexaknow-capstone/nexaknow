from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from app.audit.application.ports import AuditLog
from app.audit.infrastructure.dependencies import get_audit_log
from app.documents.adapters.inbound.api import (
    NO_STORE,
    DocumentResponse,
    forbidden,
    get_principal,
    to_response,
)
from app.documents.application.deletion_requests import (
    DeletionAlreadyRequested,
    DeletionRequestNotFound,
    approve_deletion_request,
    cancel_deletion_request,
    list_deletion_requests,
    reject_deletion_request,
    request_deletion,
)
from app.documents.application.manage_deletion import (
    delete_document,
    list_deleted_documents,
    request_early_purge,
    restore_document,
)
from app.documents.application.ports import (
    DeletionRequestRepository,
    DocumentRepository,
    DocumentStorage,
    PurgeLedger,
)
from app.documents.application.read_document import StoredFileMissing, read_document_content
from app.documents.application.review_document import DocumentNotFound
from app.documents.domain.access_policy import ActorRole, Principal
from app.documents.domain.deletion import (
    DeletionNotAllowed,
    DeletionRequest,
    InvalidDeletionTransition,
    InvalidReason,
)
from app.documents.domain.documents import Document, is_listed_for
from app.documents.infrastructure.config import (
    DocumentConfigurationError,
    get_purge_run_time,
    get_retention_days,
)
from app.documents.infrastructure.dependencies import (
    build_document_storage,
    build_purge_ledger,
    get_deletion_request_repository,
    get_document_repository,
)
from app.documents.infrastructure.purge_runner import PurgeOutcome, run_purge
from app.documents.infrastructure.purge_worker import next_run_after
from app.shared.infrastructure.rate_limit import SlidingWindowLimiter
from app.shared.infrastructure.request_session import get_session

# document viewing, deletion requests, soft deletion, restore and purge
# (docs/decisions/0020). Every endpoint takes the caller from the verified
# session (get_principal) and is authorized by the use cases
router = APIRouter(prefix="/documents", tags=["documents"])

# approved: 5 Manager deletion requests per user per 15 minutes
REQUEST_LIMITER = SlidingWindowLimiter(limit=5, window_seconds=15 * 60)


def not_found() -> HTTPException:
    return HTTPException(status_code=404, detail="Document not found", headers=NO_STORE)


def conflict(detail: str) -> HTTPException:
    return HTTPException(status_code=409, detail=detail, headers=NO_STORE)


def invalid(detail: str) -> HTTPException:
    return HTTPException(status_code=422, detail=detail, headers=NO_STORE)


def unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail="Document storage is not available", headers=NO_STORE)


# tests replace these to use temporary storage and ledgers
def get_storage_builder() -> Callable[[], DocumentStorage]:
    return build_document_storage


def get_ledger_builder() -> Callable[[], PurgeLedger]:
    return build_purge_ledger


def get_session_factory(session: Annotated[Session, Depends(get_session)]) -> sessionmaker[Session]:
    return sessionmaker(bind=session.get_bind())


def get_retention() -> timedelta:
    return timedelta(days=get_retention_days())


class ReasonRequest(BaseModel):
    reason: str


# ----- viewing ----------------------------------------------------------


# the original file for anyone who may see the document (same rule as the
# listing); unknown and invisible documents get the same 404. Sent as an
# attachment with nosniff, so the browser never renders it as a page
@router.get("/{document_id}/content")
def get_content(
    document_id: UUID,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    build_storage: Annotated[Callable[[], DocumentStorage], Depends(get_storage_builder)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    try:
        storage = build_storage()
    except DocumentConfigurationError:
        raise unavailable() from None
    try:
        document, content = read_document_content(documents, storage, audit, principal, document_id)
    except DocumentNotFound:
        session.commit()
        raise not_found() from None
    except StoredFileMissing:
        raise HTTPException(status_code=410, detail="The stored file is missing", headers=NO_STORE) from None
    session.commit()
    safe_name = document.file.filename.replace('"', "").replace("\\", "")
    return Response(
        content=content,
        media_type=document.file.content_type,
        headers={
            **NO_STORE,
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


# ----- Manager deletion requests ---------------------------------------


class DeletionRequestResponse(BaseModel):
    id: UUID
    document_id: UUID
    status: str
    requested_at: datetime
    decided_at: datetime | None
    # Super Admin only: the reason and who asked
    reason: str | None = None
    requested_by: str | None = None
    # the document name while the caller may still see it, otherwise null
    filename: str | None = None


def request_response(
    request: DeletionRequest, principal: Principal, document: Document | None
) -> DeletionRequestResponse:
    admin = principal.role is ActorRole.SUPER_ADMIN
    visible = document is not None and (admin or is_listed_for(document, principal))
    return DeletionRequestResponse(
        id=request.id,
        document_id=request.document_id,
        status=request.status.value,
        requested_at=request.requested_at,
        decided_at=request.decided_at,
        reason=request.reason if admin else None,
        requested_by=request.requested_by if admin else None,
        filename=document.file.filename if visible else None,
    )


@router.post("/{document_id}/deletion-requests", response_model=DeletionRequestResponse, status_code=201)
def post_deletion_request(
    document_id: UUID,
    body: ReasonRequest,
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    requests: Annotated[DeletionRequestRepository, Depends(get_deletion_request_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> DeletionRequestResponse:
    if principal.role is ActorRole.MANAGER:
        retry_after = REQUEST_LIMITER.check(principal.user_id)
        if retry_after:
            raise HTTPException(
                status_code=429, detail="Too many deletion requests. Try again later.",
                headers={**NO_STORE, "Retry-After": str(int(retry_after))},
            )
    try:
        request = request_deletion(documents, requests, audit, principal, document_id, body.reason)
    except DeletionNotAllowed:
        session.commit()
        raise forbidden("Deletion request not allowed") from None
    except DocumentNotFound:
        session.commit()
        raise not_found() from None
    except InvalidReason as error:
        raise invalid(str(error)) from None
    except DeletionAlreadyRequested:
        raise conflict("Deletion already requested") from None
    session.commit()
    response.headers.update(NO_STORE)
    return request_response(request, principal, documents.get(document_id))


# Super Admin: pending requests with reasons; Manager: their own requests
@router.get("/deletion-requests", response_model=list[DeletionRequestResponse])
def get_deletion_requests(
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    requests: Annotated[DeletionRequestRepository, Depends(get_deletion_request_repository)],
) -> list[DeletionRequestResponse]:
    response.headers.update(NO_STORE)
    return [
        request_response(r, principal, documents.get(r.document_id))
        for r in list_deletion_requests(requests, principal)
    ]


def _decide(session: Session, decide: Callable[[], object]) -> object:
    try:
        result = decide()
    except DeletionNotAllowed:
        session.commit()
        raise forbidden("Not allowed") from None
    except DeletionRequestNotFound:
        session.commit()
        raise HTTPException(status_code=404, detail="Request not found", headers=NO_STORE) from None
    except DocumentNotFound:
        raise not_found() from None
    except InvalidDeletionTransition:
        raise conflict("The request or document is no longer in that state") from None
    except InvalidReason as error:
        raise invalid(str(error)) from None
    session.commit()
    return result


@router.post("/deletion-requests/{request_id}/cancel", response_model=DeletionRequestResponse)
def post_cancel_request(
    request_id: UUID,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    requests: Annotated[DeletionRequestRepository, Depends(get_deletion_request_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> DeletionRequestResponse:
    request = _decide(session, lambda: cancel_deletion_request(requests, audit, principal, request_id))
    return request_response(request, principal, documents.get(request.document_id))


@router.post("/deletion-requests/{request_id}/reject", response_model=DeletionRequestResponse)
def post_reject_request(
    request_id: UUID,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    requests: Annotated[DeletionRequestRepository, Depends(get_deletion_request_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> DeletionRequestResponse:
    request = _decide(session, lambda: reject_deletion_request(requests, audit, principal, request_id))
    return request_response(request, principal, documents.get(request.document_id))


@router.post("/deletion-requests/{request_id}/approve", response_model=DocumentResponse)
def post_approve_request(
    request_id: UUID,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    requests: Annotated[DeletionRequestRepository, Depends(get_deletion_request_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
    retention: Annotated[timedelta, Depends(get_retention)],
) -> DocumentResponse:
    return to_response(_decide(session, lambda: approve_deletion_request(
        documents, requests, audit, principal, request_id, retention
    )))


# ----- Super Admin: soft delete, restore, deleted view, purge ----------


class DeletedDocumentResponse(DocumentResponse):
    deleted_at: datetime
    deletion_source: str
    purge_after: datetime
    purge_state: str
    purge_requested_at: datetime | None
    purge_attempts: int
    last_purge_attempt_at: datetime | None
    # a fixed code such as storage_unavailable, never internal details
    last_purge_error: str | None
    next_purge_run_at: datetime


def deleted_response(document: Document, next_run: datetime) -> DeletedDocumentResponse:
    deletion = document.deletion
    return DeletedDocumentResponse(
        **to_response(document).model_dump(),
        deleted_at=deletion.deleted_at,
        deletion_source=deletion.source.value,
        purge_after=deletion.purge_after,
        purge_state=deletion.purge_state.value,
        purge_requested_at=deletion.purge_requested_at,
        purge_attempts=deletion.purge_attempts,
        last_purge_attempt_at=deletion.last_purge_attempt_at,
        last_purge_error=deletion.last_purge_error.value if deletion.last_purge_error else None,
        next_purge_run_at=next_run,
    )


def _next_run() -> datetime:
    return next_run_after(datetime.now(UTC), *get_purge_run_time())


@router.delete("/{document_id}", response_model=DocumentResponse)
def delete_document_endpoint(
    document_id: UUID,
    body: ReasonRequest,
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    requests: Annotated[DeletionRequestRepository, Depends(get_deletion_request_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
    retention: Annotated[timedelta, Depends(get_retention)],
) -> DocumentResponse:
    deleted = _decide(session, lambda: delete_document(
        documents, requests, audit, principal, document_id, body.reason, retention
    ))
    response.headers.update(NO_STORE)
    return to_response(deleted)


@router.post("/{document_id}/restore", response_model=DocumentResponse)
def post_restore(
    document_id: UUID,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> DocumentResponse:
    return to_response(_decide(session, lambda: restore_document(documents, audit, principal, document_id)))


@router.get("/deleted", response_model=list[DeletedDocumentResponse])
def get_deleted(
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> list[DeletedDocumentResponse]:
    deleted = _decide(session, lambda: list_deleted_documents(documents, audit, principal))
    response.headers.update(NO_STORE)
    next_run = _next_run()
    return [deleted_response(d, next_run) for d in deleted]


class PurgeResponse(BaseModel):
    document_id: UUID
    # purged only after verified deletion; failed means it will be retried
    status: str


# early permanent deletion of a soft-deleted document, with a reason. 200
# only after the purge is verified; 202 when it failed and will be retried
# at the next daily run
@router.post("/{document_id}/purge", responses={202: {"model": PurgeResponse}})
def post_purge(
    document_id: UUID,
    body: ReasonRequest,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
    session_factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    build_storage: Annotated[Callable[[], DocumentStorage], Depends(get_storage_builder)],
    build_ledger: Annotated[Callable[[], PurgeLedger], Depends(get_ledger_builder)],
) -> Response:
    _decide(session, lambda: request_early_purge(documents, audit, principal, document_id, body.reason))
    session.close()
    try:
        storage = build_storage()
    except DocumentConfigurationError:
        raise unavailable() from None
    outcome = run_purge(session_factory, storage, build_ledger(), document_id, principal.user_id)
    if outcome is PurgeOutcome.PURGED:
        status_code, status = 200, "purged"
    elif outcome is PurgeOutcome.FAILED:
        status_code, status = 202, "failed"
    else:
        raise conflict("The purge is already in progress")
    return Response(
        content=PurgeResponse(document_id=document_id, status=status).model_dump_json(),
        status_code=status_code,
        media_type="application/json",
        headers=NO_STORE,
    )
