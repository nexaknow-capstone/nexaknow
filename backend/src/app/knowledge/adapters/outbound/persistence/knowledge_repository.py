import re
from uuid import UUID, uuid4

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.knowledge.adapters.outbound.persistence.models import (
    DocumentChunkRecord,
    DocumentIndexStateRecord,
)
from app.knowledge.adapters.outbound.persistence.vector_type import to_vector_literal
from app.knowledge.application.ports import (
    EmbeddedChunk,
    IndexStatus,
    RetrievedChunk,
)
from app.knowledge.domain.chunks import IndexProblem, IndexState

# reciprocal rank fusion constant (the usual 60): a chunk ranked well by
# either search, or by both, rises to the top
RRF_K = 60

_TOKEN = re.compile(r"[^\W_]+(?:[-.,][^\W_]+)*")


# the full-text side of hybrid search looks only for the exact codes and
# long numbers in a question ("STOCK-DELTA-6419", "AF-02-14", "6419"), each
# as an exact phrase, joined with OR. Embeddings are weakest at exact codes;
# ordinary words are left to the semantic search, since requiring every word
# of a whole question almost never matches. A number written with
# separators ("10,000") is left out: the index splits it into groups such as
# "000" that would match unrelated amounts. Empty when there are none
def keyword_query(question: str) -> str:
    terms: list[str] = []
    for token in _TOKEN.findall(question):
        digits = any(ch.isdigit() for ch in token)
        letters = any(ch.isalpha() for ch in token)
        separated = "," in token or "." in token
        is_code = not separated and (
            (digits and (letters or len(token) >= 3)) or ("-" in token and token.isupper())
        )
        if is_code and token not in terms:
            terms.append(token)
    return " OR ".join(f'"{term}"' for term in terms)


def _to_status(record: DocumentIndexStateRecord) -> IndexStatus:
    return IndexStatus(
        document_id=record.document_id,
        state=IndexState(record.state),
        attempts=record.attempts or 0,
        problem=IndexProblem(record.problem) if record.problem else None,
        indexed_at=record.indexed_at,
        chunk_count=record.chunk_count or 0,
    )


# implements KnowledgeRepository with SQLAlchemy and pgvector; never commits
class SqlAlchemyKnowledgeRepository:
    def __init__(self, session: Session):
        self._session = session

    def status(self, document_id: UUID) -> IndexStatus | None:
        record = self._session.get(DocumentIndexStateRecord, document_id)
        return _to_status(record) if record else None

    def statuses(self, document_ids: list[UUID]) -> dict[UUID, IndexStatus]:
        if not document_ids:
            return {}
        query = select(DocumentIndexStateRecord).where(
            DocumentIndexStateRecord.document_id.in_(document_ids)
        )
        return {r.document_id: _to_status(r) for r in self._session.scalars(query)}

    def set_status(self, status: IndexStatus) -> None:
        self._session.merge(DocumentIndexStateRecord(
            document_id=status.document_id,
            state=status.state.value,
            attempts=status.attempts,
            problem=status.problem.value if status.problem else None,
            indexed_at=status.indexed_at,
            chunk_count=status.chunk_count,
        ))
        self._session.flush()

    def replace_chunks(self, document_id: UUID, chunks: list[EmbeddedChunk]) -> None:
        self._session.execute(delete(DocumentChunkRecord).where(DocumentChunkRecord.document_id == document_id))
        self._session.add_all(
            DocumentChunkRecord(
                id=uuid4(),
                document_id=document_id,
                position=item.chunk.position,
                content=item.chunk.content,
                location=item.chunk.location,
                embedding=item.embedding,
            )
            for item in chunks
        )
        self._session.flush()

    # hybrid retrieval (specification §8): the nearest chunks by cosine
    # distance and the best full-text matches of the question's codes
    # (keyword_query), each limited to `limit`, fused by reciprocal rank.
    # Only chunks of the given, already
    # authorized documents are searched, and the join re-checks in SQL that
    # each document is still approved and not deleted, so a document deleted
    # a moment ago can never be returned
    def search(
        self, document_ids: list[UUID], query_text: str, query_embedding: list[float], limit: int
    ) -> list[RetrievedChunk]:
        if not document_ids:
            return []
        rows = self._session.execute(
            text(
                """
                WITH allowed AS (
                    SELECT c.id, c.embedding, c.content_tsv
                    FROM document_chunks c
                    JOIN documents d ON d.id = c.document_id
                    WHERE c.document_id = ANY(:ids)
                      AND d.deleted_at IS NULL
                      AND d.status = 'approved'
                ),
                vec AS (
                    SELECT id,
                           1 - (embedding <=> CAST(:embedding AS vector)) AS similarity,
                           row_number() OVER (ORDER BY embedding <=> CAST(:embedding AS vector)) AS rank
                    FROM allowed
                    ORDER BY embedding <=> CAST(:embedding AS vector)
                    LIMIT :limit
                ),
                txt AS (
                    SELECT id,
                           row_number() OVER (
                               ORDER BY ts_rank(content_tsv, websearch_to_tsquery('simple', :query)) DESC
                           ) AS rank
                    FROM allowed
                    WHERE CAST(:query AS text) <> ''
                      AND content_tsv @@ websearch_to_tsquery('simple', :query)
                    LIMIT :limit
                )
                SELECT c.document_id, c.position, c.content, c.location,
                       COALESCE(1.0 / (:k + vec.rank), 0) + COALESCE(1.0 / (:k + txt.rank), 0) AS score,
                       vec.similarity,
                       txt.id IS NOT NULL AS keyword_match
                FROM document_chunks c
                LEFT JOIN vec ON vec.id = c.id
                LEFT JOIN txt ON txt.id = c.id
                WHERE vec.id IS NOT NULL OR txt.id IS NOT NULL
                ORDER BY score DESC, c.document_id, c.position
                LIMIT :limit
                """
            ),
            {
                "ids": list(document_ids),
                "embedding": to_vector_literal(query_embedding),
                "query": keyword_query(query_text),
                "limit": limit,
                "k": RRF_K,
            },
        )
        return [
            RetrievedChunk(
                document_id=row.document_id,
                position=row.position,
                content=row.content,
                location=row.location,
                score=float(row.score),
                similarity=float(row.similarity) if row.similarity is not None else None,
                keyword_match=bool(row.keyword_match),
            )
            for row in rows
        ]
