from datetime import UTC, datetime

from app.knowledge.application.ports import (
    DocumentSource,
    EmbeddedChunk,
    EmbeddingProvider,
    EmbeddingsUnavailable,
    ExtractionFailed,
    IndexableDocument,
    IndexStatus,
    KnowledgeRepository,
    TextExtractor,
)
from app.knowledge.domain.chunks import DocumentTooLarge, IndexProblem, IndexState, chunk_segments


# marks the document as being indexed; committed by the caller first, so a
# crash leaves a visible "indexing" state rather than nothing
def start_indexing(repository: KnowledgeRepository, document: IndexableDocument) -> IndexStatus:
    previous = repository.status(document.id)
    status = IndexStatus(
        document_id=document.id,
        state=IndexState.INDEXING,
        attempts=(previous.attempts if previous else 0) + 1,
        problem=None,
        indexed_at=previous.indexed_at if previous else None,
        chunk_count=previous.chunk_count if previous else 0,
    )
    repository.set_status(status)
    return status


# extract → chunk → embed → store (specification §7, docs/decisions/0022).
# Only approved, not deleted documents reach here (DocumentSource). The
# chunks replace any earlier ones in the caller's transaction. Returns the
# final status; temporary problems are FAILED (retried), permanent ones
# NOT_INDEXABLE
def index_document(
    repository: KnowledgeRepository,
    source: DocumentSource,
    embeddings: EmbeddingProvider,
    extract: TextExtractor,
    document: IndexableDocument,
    started: IndexStatus,
) -> IndexStatus:
    def finish(state: IndexState, problem: IndexProblem | None = None, chunks: int = 0) -> IndexStatus:
        status = IndexStatus(
            document_id=document.id,
            state=state,
            attempts=started.attempts,
            problem=problem,
            indexed_at=datetime.now(UTC) if state is IndexState.INDEXED else started.indexed_at,
            chunk_count=chunks if state is IndexState.INDEXED else started.chunk_count,
        )
        repository.set_status(status)
        return status

    try:
        content = source.read(document)
    except OSError:
        return finish(IndexState.FAILED, IndexProblem.STORAGE_UNAVAILABLE)
    try:
        segments = extract(content, document.content_type)
    except ExtractionFailed:
        return finish(IndexState.NOT_INDEXABLE, IndexProblem.EXTRACTION_FAILED)
    try:
        chunks = chunk_segments(segments)
    except DocumentTooLarge:
        return finish(IndexState.NOT_INDEXABLE, IndexProblem.TOO_LARGE)
    if not chunks:
        return finish(IndexState.NOT_INDEXABLE, IndexProblem.NO_TEXT)
    try:
        vectors = embeddings.embed([chunk.content for chunk in chunks])
    except EmbeddingsUnavailable:
        return finish(IndexState.FAILED, IndexProblem.EMBEDDINGS_UNAVAILABLE)
    repository.replace_chunks(
        document.id, [EmbeddedChunk(chunk, vector) for chunk, vector in zip(chunks, vectors, strict=True)]
    )
    return finish(IndexState.INDEXED, chunks=len(chunks))
