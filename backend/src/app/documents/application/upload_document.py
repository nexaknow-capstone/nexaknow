from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_denial, record_success
from app.documents.application.file_validation import validate_upload
from app.documents.application.ports import (
    DocumentRepository,
    DocumentStorage,
    MalwareScanner,
    ScanVerdict,
    UserDirectory,
)
from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    SubjectType,
    rule_within_manager_scope,
)
from app.documents.domain.documents import (
    Document,
    DocumentStatus,
    StoredFile,
    UploadNotAllowed,
    check_upload_allowed,
    submit_document,
)

UPLOAD_ACTION = "document.upload"
APPROVE_ACTION = "document.approve"
BLOCKED_ACTION = "document.upload_blocked"
SCAN_FAILED_ACTION = "document.scan_failed"


class RulesOutOfScope(Exception):
    pass


class UploadBlocked(Exception):
    def __init__(self, verdict: ScanVerdict):
        super().__init__("Upload blocked by malware scanning")
        self.verdict = verdict


@dataclass(frozen=True)
class UploadRequest:
    filename: str
    content: bytes
    owning_department: str
    access_rules: tuple[AccessRule, ...]


# upload pipeline (section 15): authorization → size/type/content checks →
# malware scan → store → record. Nothing is committed here; the caller
# commits the document and its audit events together
def upload_document(
    documents: DocumentRepository,
    storage: DocumentStorage,
    scanner: MalwareScanner,
    directory: UserDirectory,
    audit: AuditLog,
    uploader: Principal,
    request: UploadRequest,
    max_bytes: int,
) -> Document:
    authorize_uploader(audit, uploader, request.owning_department)
    authorize_access_rules(audit, directory, uploader, request.access_rules)

    content_type = validate_upload(request.filename, request.content, max_bytes)

    # fail closed: infected files and scanner errors are never stored
    verdict = _scan(scanner, request.content)
    if verdict is not ScanVerdict.CLEAN:
        action = BLOCKED_ACTION if verdict is ScanVerdict.INFECTED else SCAN_FAILED_ACTION
        record_denial(audit, uploader.user_id, action)
        raise UploadBlocked(verdict)

    storage_key = storage.put(request.content)
    try:
        document = submit_document(
            uploader,
            uuid4(),
            StoredFile(
                filename=request.filename,
                content_type=content_type,
                size_bytes=len(request.content),
                sha256=sha256(request.content).hexdigest(),
                storage_key=storage_key,
            ),
            request.owning_department,
            request.access_rules,
            datetime.now(UTC),
        )
        documents.save(document)
        record_success(audit, uploader.user_id, UPLOAD_ACTION, str(document.id))
        if document.status is DocumentStatus.APPROVED:
            record_success(audit, uploader.user_id, APPROVE_ACTION, str(document.id))
    except Exception:
        # any failure after storing must not leave an orphaned file behind;
        # the error itself is re-raised unchanged
        storage.delete(storage_key)
        raise
    return document


# the two authorization steps of an upload. upload_document runs both; the
# HTTP adapter also calls them before it parses or reads anything else, so
# an unauthorized caller is always denied and audited first. Calling them
# twice is harmless: only denials are audited

# may this caller upload into this department at all?
def authorize_uploader(audit: AuditLog, uploader: Principal, owning_department: str) -> None:
    try:
        check_upload_allowed(uploader, owning_department)
    except UploadNotAllowed:
        record_denial(audit, uploader.user_id, UPLOAD_ACTION)
        raise


# are the proposed rules within a Manager's scope (docs/decisions/0009)?
def authorize_access_rules(
    audit: AuditLog,
    directory: UserDirectory,
    uploader: Principal,
    rules: tuple[AccessRule, ...],
) -> None:
    if uploader.role is not ActorRole.MANAGER:
        return
    for rule in rules:
        subject_department = (
            directory.department_of(rule.subject_value)
            if rule.subject_type is SubjectType.USER
            else None
        )
        if not rule_within_manager_scope(rule, uploader.department, subject_department):
            record_denial(audit, uploader.user_id, UPLOAD_ACTION)
            raise RulesOutOfScope(rule.subject_value)


# a scanner that raises instead of returning ERROR is still treated as an
# error, so a broken scanner can never let a file through
def _scan(scanner: MalwareScanner, content: bytes) -> ScanVerdict:
    try:
        return scanner.scan(content)
    except Exception:  # noqa: BLE001 - deliberate: any failure must fail closed
        return ScanVerdict.ERROR
