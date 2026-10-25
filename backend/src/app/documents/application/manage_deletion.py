from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_denial, record_success
from app.documents.application.ports import DeletionRequestRepository, DocumentRepository
from app.documents.application.review_document import DocumentNotFound
from app.documents.domain.access_policy import Principal
from app.documents.domain.deletion import (
    DeletionNotAllowed,
    DeletionSource,
    RequestResolution,
    RequestStatus,
)
from app.documents.domain.documents import Document, check_deleter

DELETE_ACTION = "document.delete"
RESTORE_ACTION = "document.restore"
REQUEST_PURGE_ACTION = "document.request_purge"


# the actor is checked before the lookup, so a refused caller learns
# nothing about which ids exist; the refusal is audited
def _authorize(audit: AuditLog, actor: Principal, action: str, document_id: UUID) -> None:
    try:
        check_deleter(actor)
    except DeletionNotAllowed:
        record_denial(audit, actor.user_id, action, str(document_id))
        raise


def _load(documents: DocumentRepository, document_id: UUID) -> Document:
    document = documents.get_for_update(document_id)
    if document is None:
        raise DocumentNotFound(document_id)
    return document


# Super Admin soft-deletes a document in any approval status, with a
# reason (docs/decisions/0020). It leaves every listing and future
# retrieval at once. A pending Manager request is closed as approved with
# resolution direct_delete, so the audit trail tells a direct deletion
# from an explicit approval. Nothing is committed here
def delete_document(
    documents: DocumentRepository,
    requests: DeletionRequestRepository,
    audit: AuditLog,
    actor: Principal,
    document_id: UUID,
    reason: str,
    retention: timedelta,
) -> Document:
    _authorize(audit, actor, DELETE_ACTION, document_id)
    now = datetime.now(UTC)
    document = _load(documents, document_id)
    deleted = document.soft_delete(actor, now, retention, DeletionSource.DIRECT, reason)
    pending = requests.pending_for(document_id)
    if pending is not None:
        requests.save(pending.close(
            RequestStatus.APPROVED, actor.user_id, now, RequestResolution.DIRECT_DELETE
        ))
    documents.save(deleted)
    record_success(audit, actor.user_id, DELETE_ACTION, str(document_id))
    return deleted


# only while the purge has not entered its irreversible phase; restores the
# same status, review data and access rules, and cancels an early purge
# that has not started
def restore_document(
    documents: DocumentRepository, audit: AuditLog, actor: Principal, document_id: UUID
) -> Document:
    _authorize(audit, actor, RESTORE_ACTION, document_id)
    restored = _load(documents, document_id).restore(actor)
    documents.save(restored)
    record_success(audit, actor.user_id, RESTORE_ACTION, str(document_id))
    return restored


# orders an early permanent deletion of a soft-deleted document, with a
# reason; the caller then runs the purge at once (0020). Deviates from
# specification decision 65 by explicit product decision
def request_early_purge(
    documents: DocumentRepository, audit: AuditLog, actor: Principal, document_id: UUID,
    reason: str,
) -> Document:
    _authorize(audit, actor, REQUEST_PURGE_ACTION, document_id)
    ordered = _load(documents, document_id).request_early_purge(actor, datetime.now(UTC), reason)
    documents.save(ordered)
    record_success(audit, actor.user_id, REQUEST_PURGE_ACTION, str(document_id))
    return ordered


# the Super Admin's administrative view of soft-deleted documents
def list_deleted_documents(
    documents: DocumentRepository, audit: AuditLog, actor: Principal
) -> list[Document]:
    try:
        check_deleter(actor)
    except DeletionNotAllowed:
        record_denial(audit, actor.user_id, "document.list_deleted")
        raise
    return documents.list_deleted()
