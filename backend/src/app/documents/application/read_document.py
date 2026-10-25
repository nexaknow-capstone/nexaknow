from uuid import UUID

from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_denial, record_success
from app.documents.application.ports import DocumentRepository, DocumentStorage
from app.documents.application.review_document import DocumentNotFound
from app.documents.domain.access_policy import Principal
from app.documents.domain.documents import Document, is_listed_for

DOWNLOAD_ACTION = "document.download"


class StoredFileMissing(Exception):
    pass


# the original file, for whoever may see the document in listings: the
# same is_listed_for rule, so deleted, pending (except to its uploader),
# rejected and restricted documents can never be downloaded. A document
# the caller may not see answers exactly like an unknown id. Successful
# downloads and refusals are audited; nothing else is written
def read_document_content(
    documents: DocumentRepository,
    storage: DocumentStorage,
    audit: AuditLog,
    principal: Principal,
    document_id: UUID,
) -> tuple[Document, bytes]:
    document = documents.get(document_id)
    if document is None or not is_listed_for(document, principal):
        record_denial(audit, principal.user_id, DOWNLOAD_ACTION, str(document_id))
        raise DocumentNotFound(document_id)
    try:
        content = storage.get(document.file.storage_key)
    except FileNotFoundError:
        raise StoredFileMissing() from None
    record_success(audit, principal.user_id, DOWNLOAD_ACTION, str(document_id))
    return document, content
