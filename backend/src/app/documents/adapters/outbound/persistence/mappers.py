from app.documents.adapters.outbound.persistence.models import (
    DocumentAccessRuleRecord,
    DocumentRecord,
)
from app.documents.domain.access_policy import AccessRule, RuleEffect, SubjectType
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
    )
