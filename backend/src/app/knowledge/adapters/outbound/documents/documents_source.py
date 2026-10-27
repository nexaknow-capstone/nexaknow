from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
)
from app.documents.adapters.outbound.persistence.models import DocumentRecord
from app.documents.application.ports import DocumentStorage
from app.documents.domain.access_policy import Principal
from app.documents.domain.documents import DocumentStatus, is_retrievable_for
from app.knowledge.adapters.outbound.persistence.models import DocumentIndexStateRecord
from app.knowledge.application.ports import IndexableDocument
from app.knowledge.domain.chunks import IndexState

# failed indexing is retried this many times before it waits for a reindex
MAX_INDEX_ATTEMPTS = 10


# implements DocumentSource on the Documents module (docs/decisions/0022).
# Retrieval permissions come from Documents' own retrieval rule
# (is_retrievable_for, docs/decisions/0027), applied to the documents the
# caller may list: Knowledge never decides access itself
class DocumentsSource:
    def __init__(self, session: Session, storage: DocumentStorage | None = None):
        self._session = session
        self._storage = storage

    def documents_to_index(self, limit: int) -> list[IndexableDocument]:
        state = DocumentIndexStateRecord
        query = (
            select(DocumentRecord)
            .outerjoin(state, state.document_id == DocumentRecord.id)
            .where(
                DocumentRecord.status == DocumentStatus.APPROVED.value,
                DocumentRecord.deleted_at.is_(None),
                or_(
                    state.document_id.is_(None),
                    state.state == IndexState.QUEUED.value,
                    and_(state.state == IndexState.FAILED.value, state.attempts < MAX_INDEX_ATTEMPTS),
                ),
            )
            .order_by(DocumentRecord.uploaded_at)
            .limit(limit)
        )
        return [
            IndexableDocument(r.id, r.filename, r.content_type, r.storage_key)
            for r in self._session.scalars(query)
        ]

    def read(self, document: IndexableDocument) -> bytes:
        if self._storage is None:
            raise OSError("no document storage configured")
        return self._storage.get(document.storage_key)

    # every document the caller may retrieve is one they may list, so the
    # listing query narrows the candidates and the retrieval rule decides
    def retrievable_ids(self, principal: Principal) -> list[UUID]:
        listed = SqlAlchemyDocumentRepository(self._session).list_for(principal)
        return [d.id for d in listed if is_retrievable_for(d, principal)]

    def filenames(self, document_ids: list[UUID]) -> dict[UUID, str]:
        if not document_ids:
            return {}
        query = select(DocumentRecord.id, DocumentRecord.filename).where(DocumentRecord.id.in_(document_ids))
        return {row.id: row.filename for row in self._session.execute(query)}
