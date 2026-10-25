from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_denial, record_success
from app.documents.application.ports import DeletionRequestRepository, DocumentRepository
from app.documents.application.review_document import DocumentNotFound
from app.documents.domain.access_policy import ActorRole, Principal
from app.documents.domain.deletion import (
    DeletionNotAllowed,
    DeletionRequest,
    DeletionSource,
    InvalidDeletionTransition,
    RequestResolution,
    RequestStatus,
    check_reason,
)
from app.documents.domain.documents import Document, check_deleter, is_listed_for

REQUEST_ACTION = "document.request_deletion"
CANCEL_ACTION = "document.cancel_deletion_request"
REJECT_ACTION = "document.reject_deletion_request"
APPROVE_ACTION = "document.approve_deletion_request"


class DeletionRequestNotFound(Exception):
    pass


class DeletionAlreadyRequested(Exception):
    pass


# a Manager asks to delete a document of their own department that they
# can see, regardless of who uploaded it, with a reason of 1-500
# characters (docs/decisions/0020). The document stays available until a
# Super Admin approves. A document the Manager cannot see answers exactly
# like an unknown id, so its existence is not revealed; every refusal is
# audited. Nothing is committed here
def request_deletion(
    documents: DocumentRepository,
    requests: DeletionRequestRepository,
    audit: AuditLog,
    actor: Principal,
    document_id: UUID,
    reason: str,
) -> DeletionRequest:
    if actor.role is not ActorRole.MANAGER:
        record_denial(audit, actor.user_id, REQUEST_ACTION, str(document_id))
        raise DeletionNotAllowed(actor.user_id)
    clean = check_reason(reason)
    document = documents.get_for_update(document_id)
    if (
        document is None
        or not is_listed_for(document, actor)
        or document.owning_department != actor.department
    ):
        record_denial(audit, actor.user_id, REQUEST_ACTION, str(document_id))
        raise DocumentNotFound(document_id)
    if requests.pending_for(document_id) is not None:
        raise DeletionAlreadyRequested()
    request = DeletionRequest(
        id=uuid4(), document_id=document_id, requested_by=actor.user_id,
        requested_at=datetime.now(UTC), reason=clean,
    )
    requests.add(request)
    record_success(audit, actor.user_id, REQUEST_ACTION, str(document_id))
    return request


# only the Manager who asked, and only while pending
def cancel_deletion_request(
    requests: DeletionRequestRepository, audit: AuditLog, actor: Principal, request_id: UUID
) -> DeletionRequest:
    request = requests.get_for_update(request_id)
    if request is None or request.requested_by != actor.user_id:
        record_denial(audit, actor.user_id, CANCEL_ACTION, str(request_id))
        raise DeletionRequestNotFound()
    cancelled = request.close(RequestStatus.CANCELLED, actor.user_id, datetime.now(UTC))
    requests.save(cancelled)
    record_success(audit, actor.user_id, CANCEL_ACTION, str(request.document_id))
    return cancelled


def _load_request_for_super_admin(
    requests: DeletionRequestRepository, audit: AuditLog, actor: Principal, request_id: UUID,
    action: str,
) -> DeletionRequest:
    try:
        check_deleter(actor)
    except DeletionNotAllowed:
        record_denial(audit, actor.user_id, action, str(request_id))
        raise
    request = requests.get_for_update(request_id)
    if request is None:
        raise DeletionRequestNotFound()
    return request


# the document is unchanged
def reject_deletion_request(
    requests: DeletionRequestRepository, audit: AuditLog, actor: Principal, request_id: UUID
) -> DeletionRequest:
    request = _load_request_for_super_admin(requests, audit, actor, request_id, REJECT_ACTION)
    rejected = request.close(RequestStatus.REJECTED, actor.user_id, datetime.now(UTC))
    requests.save(rejected)
    record_success(audit, actor.user_id, REJECT_ACTION, str(request.document_id))
    return rejected


# soft-deletes the document; the request is closed as approved with
# resolution explicit
def approve_deletion_request(
    documents: DocumentRepository,
    requests: DeletionRequestRepository,
    audit: AuditLog,
    actor: Principal,
    request_id: UUID,
    retention: timedelta,
) -> Document:
    request = _load_request_for_super_admin(requests, audit, actor, request_id, APPROVE_ACTION)
    if request.status is not RequestStatus.PENDING:
        raise InvalidDeletionTransition(request.status.value)
    document = documents.get_for_update(request.document_id)
    if document is None:
        raise DocumentNotFound(request.document_id)
    now = datetime.now(UTC)
    deleted = document.soft_delete(actor, now, retention, DeletionSource.REQUEST, None)
    requests.save(request.close(
        RequestStatus.APPROVED, actor.user_id, now, RequestResolution.EXPLICIT
    ))
    documents.save(deleted)
    record_success(audit, actor.user_id, APPROVE_ACTION, str(request.document_id))
    return deleted


# Super Admin: every pending request with its reason; Manager: only their
# own requests (status and dates). Employees have none (0020, approved 26, 37)
def list_deletion_requests(
    requests: DeletionRequestRepository, actor: Principal
) -> list[DeletionRequest]:
    if actor.role is ActorRole.SUPER_ADMIN:
        return requests.list_pending()
    if actor.role is ActorRole.MANAGER:
        return requests.list_by_requester(actor.user_id)
    return []
