import asyncio
import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.documents.application.ports import DocumentStorage
from app.documents.infrastructure.config import DocumentConfigurationError
from app.documents.infrastructure.dependencies import build_document_storage
from app.knowledge.adapters.outbound.documents.documents_source import DocumentsSource
from app.knowledge.adapters.outbound.extraction.text_extractor import extract_text
from app.knowledge.adapters.outbound.persistence.knowledge_repository import (
    SqlAlchemyKnowledgeRepository,
)
from app.knowledge.application.index_document import index_document, start_indexing
from app.knowledge.application.ports import EmbeddingProvider, IndexStatus
from app.knowledge.domain.chunks import IndexState
from app.knowledge.infrastructure.config import indexing_interval_seconds
from app.knowledge.infrastructure.dependencies import build_embeddings, embeddings_configured

logger = logging.getLogger(__name__)
BATCH = 10


# indexes up to `limit` documents that need it, each in two transactions
# (mark indexing; then chunks and final state). Returns the final statuses
def index_pending(
    session_factory: sessionmaker[Session],
    storage: DocumentStorage,
    embeddings: EmbeddingProvider,
    limit: int = BATCH,
) -> list[IndexStatus]:
    with session_factory() as session:
        pending = DocumentsSource(session).documents_to_index(limit)
    results = []
    for document in pending:
        try:
            with session_factory() as session:
                started = start_indexing(SqlAlchemyKnowledgeRepository(session), document)
                session.commit()
            with session_factory() as session:
                status = index_document(
                    SqlAlchemyKnowledgeRepository(session), DocumentsSource(session, storage),
                    embeddings, extract_text, document, started,
                )
                session.commit()
            results.append(status)
            if status.state is not IndexState.INDEXED:
                logger.info("document %s not indexed: %s", document.id, status.problem.value if status.problem else "")
        except SQLAlchemyError:
            # e.g. the document was purged meanwhile; the next run decides again
            logger.warning("indexing %s failed in the database", document.id, exc_info=True)
    return results


# the in-process indexer (docs/decisions/0022): polls for approved documents
# that need indexing. It does nothing while no embedding provider is
# configured, so documents simply stay queued until a key is added
async def indexing_worker(session_factory: sessionmaker[Session]) -> None:
    while True:
        try:
            if embeddings_configured():
                storage = build_document_storage()
                await asyncio.to_thread(index_pending, session_factory, storage, build_embeddings())
        except DocumentConfigurationError as error:
            logger.error("indexing skipped: %s", error)
        except Exception:  # noqa: BLE001 - one bad run must not stop the worker
            logger.exception("indexing run failed")
        await asyncio.sleep(indexing_interval_seconds())
