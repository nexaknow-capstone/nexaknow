from datetime import UTC, datetime
from uuid import UUID

from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_denial, record_success
from app.documents.application.ports import DocumentRepository
from app.documents.domain.access_policy import AccessRule, Principal
from app.documents.domain.documents import Document, ReviewNotAllowed, check_reviewer

APPROVE_ACTION = "document.approve"
REJECT_ACTION = "document.reject"


class DocumentNotFound(Exception):
    def __init__(self, document_id: UUID):
        super().__init__("Document not found")
        self.document_id = document_id


# Super Admin approves a pending document, optionally replacing the
# Manager's proposed rules (decision 34). Nothing is committed here
def approve_document(
    documents: DocumentRepository,
    audit: AuditLog,
    reviewer: Principal,
    document_id: UUID,
    access_rules: tuple[AccessRule, ...] | None = None,
) -> Document:
    document = _load_for_review(documents, audit, reviewer, document_id, APPROVE_ACTION)
    approved = document.approve(reviewer, datetime.now(UTC), access_rules)
    documents.save(approved)
    record_success(audit, reviewer.user_id, APPROVE_ACTION, str(document_id))
    return approved


# REJECTED is final (docs/decisions/0010)
def reject_document(
    documents: DocumentRepository, audit: AuditLog, reviewer: Principal, document_id: UUID
) -> Document:
    document = _load_for_review(documents, audit, reviewer, document_id, REJECT_ACTION)
    rejected = document.reject(reviewer, datetime.now(UTC))
    documents.save(rejected)
    record_success(audit, reviewer.user_id, REJECT_ACTION, str(document_id))
    return rejected


# the reviewer is checked before the lookup, so a non-Super-Admin learns
# nothing about whether the document exists; the attempt is audited
def _load_for_review(
    documents: DocumentRepository,
    audit: AuditLog,
    reviewer: Principal,
    document_id: UUID,
    action: str,
) -> Document:
    try:
        check_reviewer(reviewer)
    except ReviewNotAllowed:
        record_denial(audit, reviewer.user_id, action, str(document_id))
        raise
    document = documents.get_for_update(document_id)
    if document is None:
        raise DocumentNotFound(document_id)
    return document
