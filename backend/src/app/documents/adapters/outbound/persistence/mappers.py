from app.documents.adapters.outbound.persistence.models import (
    DeletionRequestRecord,
    DocumentAccessRuleRecord,
    DocumentRecord,
)
from app.documents.domain.access_policy import AccessRule, RuleEffect, SubjectType
from app.documents.domain.deletion import (
    Deletion,
    DeletionRequest,
    DeletionSource,
    PurgeError,
    PurgeState,
    RequestResolution,
    RequestStatus,
)
from app.documents.domain.documents import Document, DocumentStatus, StoredFile


def document_to_record(document: Document) -> DocumentRecord:
    return DocumentRecord(
        id=document.id,
        filename=document.file.filename,
        content_type=document.file.content_type,
        size_bytes=document.file.size_bytes,
        sha256=document.file.sha256,
        storage_key=document.file.storage_key,
        owning_department=document.owning_department,
        uploaded_by=document.uploaded_by,
        uploaded_at=document.uploaded_at,
        status=document.status.value,
        reviewed_by=document.reviewed_by,
        reviewed_at=document.reviewed_at,
        **_deletion_columns(document.deletion),
        access_rules=[
            DocumentAccessRuleRecord(
                document_id=document.id,
                position=position,
                effect=rule.effect.value,
                subject_type=rule.subject_type.value,
                subject_value=rule.subject_value,
            )
            for position, rule in enumerate(document.access_rules)
        ],
    )


# the enum and domain constructors reject unknown or invalid stored values,
# so corrupted rows never become documents
def record_to_document(record: DocumentRecord) -> Document:
    return Document(
        id=record.id,
        file=StoredFile(
            filename=record.filename,
            content_type=record.content_type,
            size_bytes=record.size_bytes,
            sha256=record.sha256,
            storage_key=record.storage_key,
        ),
        owning_department=record.owning_department,
        uploaded_by=record.uploaded_by,
        uploaded_at=record.uploaded_at,
        status=DocumentStatus(record.status),
        access_rules=tuple(
            AccessRule(
                RuleEffect(rule.effect), SubjectType(rule.subject_type), rule.subject_value
            )
            for rule in sorted(record.access_rules, key=lambda rule: rule.position)
        ),
        reviewed_by=record.reviewed_by,
        reviewed_at=record.reviewed_at,
        deletion=_deletion(record),
    )


def _deletion_columns(deletion: Deletion | None) -> dict:
    if deletion is None:
        return dict(
            deleted_at=None, deleted_by=None, deletion_source=None, delete_reason=None,
            purge_after=None, purge_state=None, purge_requested_at=None,
            purge_requested_by=None, purge_reason=None, purge_started_at=None,
            purge_attempts=0, last_purge_attempt_at=None, last_purge_error=None,
        )
    return dict(
        deleted_at=deletion.deleted_at,
        deleted_by=deletion.deleted_by,
        deletion_source=deletion.source.value,
        delete_reason=deletion.reason,
        purge_after=deletion.purge_after,
        purge_state=deletion.purge_state.value,
        purge_requested_at=deletion.purge_requested_at,
        purge_requested_by=deletion.purge_requested_by,
        purge_reason=deletion.purge_reason,
        purge_started_at=deletion.purge_started_at,
        purge_attempts=deletion.purge_attempts,
        last_purge_attempt_at=deletion.last_purge_attempt_at,
        last_purge_error=deletion.last_purge_error.value if deletion.last_purge_error else None,
    )


def _deletion(record: DocumentRecord) -> Deletion | None:
    if record.deleted_at is None:
        return None
    return Deletion(
        deleted_at=record.deleted_at,
        deleted_by=record.deleted_by,
        source=DeletionSource(record.deletion_source),
        reason=record.delete_reason,
        purge_after=record.purge_after,
        purge_state=PurgeState(record.purge_state),
        purge_requested_at=record.purge_requested_at,
        purge_requested_by=record.purge_requested_by,
        purge_reason=record.purge_reason,
        purge_started_at=record.purge_started_at,
        purge_attempts=record.purge_attempts or 0,
        last_purge_attempt_at=record.last_purge_attempt_at,
        last_purge_error=PurgeError(record.last_purge_error) if record.last_purge_error else None,
    )


def request_to_record(request: DeletionRequest) -> DeletionRequestRecord:
    return DeletionRequestRecord(
        id=request.id,
        document_id=request.document_id,
        requested_by=request.requested_by,
        requested_at=request.requested_at,
        reason=request.reason,
        status=request.status.value,
        resolution=request.resolution.value if request.resolution else None,
        decided_by=request.decided_by,
        decided_at=request.decided_at,
    )


def record_to_request(record: DeletionRequestRecord) -> DeletionRequest:
    return DeletionRequest(
        id=record.id,
        document_id=record.document_id,
        requested_by=record.requested_by,
        requested_at=record.requested_at,
        reason=record.reason,
        status=RequestStatus(record.status),
        resolution=RequestResolution(record.resolution) if record.resolution else None,
        decided_by=record.decided_by,
        decided_at=record.decided_at,
    )
