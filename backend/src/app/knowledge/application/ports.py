from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.knowledge.domain.chunks import Chunk, IndexProblem, IndexState, Segment


class EmbeddingsUnavailable(Exception):
    pass


class ExtractionFailed(Exception):
    pass


# turns a stored file into text segments; raises ExtractionFailed when the
# file cannot be read as its content type
class TextExtractor(Protocol):
    def __call__(self, content: bytes, content_type: str) -> list[Segment]: ...


# the embedding provider behind an abstraction (specification decision on
# provider abstraction; docs/decisions/0022). One vector per text, all of
# `dimensions` length. embed is for document chunks and embed_query for a
# search question: some providers embed the two differently (0025), but
# both always use the same model and vector size. min_similarity is the
# cosine similarity a chunk needs to count as evidence: each model has its
# own similarity scale, so the value belongs to the provider
# (docs/decisions/0028)
class EmbeddingProvider(Protocol):
    dimensions: int
    min_similarity: float

    def embed(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


# what Knowledge needs from Documents to index one document: never the
# authorization decision, which stays in the Documents module
@dataclass(frozen=True)
class IndexableDocument:
    id: UUID
    filename: str
    content_type: str
    storage_key: str


class DocumentSource(Protocol):
    # approved, not deleted documents that still need indexing
    def documents_to_index(self, limit: int) -> list[IndexableDocument]: ...

    # the original bytes; raises OSError when storage is unavailable
    def read(self, document: IndexableDocument) -> bytes: ...

    # ids the principal may retrieve: the Documents listing rule restricted
    # to approved, not deleted documents (no separate, weaker policy)
    def retrievable_ids(self, principal) -> list[UUID]: ...


@dataclass(frozen=True)
class IndexStatus:
    document_id: UUID
    state: IndexState
    attempts: int
    problem: IndexProblem | None
    indexed_at: datetime | None
    chunk_count: int


@dataclass(frozen=True)
class EmbeddedChunk:
    chunk: Chunk
    embedding: list[float]


@dataclass(frozen=True)
class RetrievedChunk:
    document_id: UUID
    position: int
    content: str
    location: str | None
    # internal relevance; never shown to users (AGENTS.md section 9)
    score: float
    # cosine similarity to the question (None when found by keywords only)
    similarity: float | None
    keyword_match: bool


class KnowledgeRepository(Protocol):
    def status(self, document_id: UUID) -> IndexStatus | None: ...

    def statuses(self, document_ids: list[UUID]) -> dict[UUID, IndexStatus]: ...

    def set_status(self, status: IndexStatus) -> None: ...

    # replaces every chunk of the document atomically with the caller's
    # transaction, so reindexing never leaves a mix of old and new chunks
    def replace_chunks(self, document_id: UUID, chunks: list[EmbeddedChunk]) -> None: ...

    # hybrid search restricted to document_ids (already authorized):
    # vector similarity and PostgreSQL full-text, fused by rank
    def search(
        self, document_ids: list[UUID], query_text: str, query_embedding: list[float], limit: int
    ) -> list[RetrievedChunk]: ...
