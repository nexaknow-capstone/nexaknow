"""knowledge chunks and index states (pgvector)

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-25
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

# matches EMBEDDING_DIMENSIONS (knowledge/adapters/outbound/embeddings)
DIMENSIONS = 1536


# matches DocumentChunkRecord and DocumentIndexStateRecord
# (docs/decisions/0022). Both tables belong to the Knowledge module and are
# removed with their document by the database cascade, so a purge leaves no
# chunks behind. content_tsv is computed by PostgreSQL ('simple'
# configuration: no stemming, safe for any language). Additive only
def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "document_index_states",
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("problem", sa.String(), nullable=True),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("chunk_count", sa.Integer(), server_default="0", nullable=False),
        sa.PrimaryKeyConstraint("document_id"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
    )
    op.execute(
        f"""
        CREATE TABLE document_chunks (
            id UUID NOT NULL,
            document_id UUID NOT NULL,
            position INTEGER NOT NULL,
            content TEXT NOT NULL,
            location VARCHAR,
            embedding vector({DIMENSIONS}) NOT NULL,
            content_tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED,
            PRIMARY KEY (id),
            FOREIGN KEY(document_id) REFERENCES documents (id) ON DELETE CASCADE,
            UNIQUE (document_id, position)
        )
        """
    )
    op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"])
    op.execute("CREATE INDEX ix_document_chunks_content_tsv ON document_chunks USING gin (content_tsv)")
    op.execute(
        "CREATE INDEX ix_document_chunks_embedding ON document_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )


# destructive for the index only: every chunk and index state is dropped
# and documents must be reindexed; the vector extension is left installed
def downgrade() -> None:
    op.drop_index("ix_document_chunks_embedding", table_name="document_chunks")
    op.drop_index("ix_document_chunks_content_tsv", table_name="document_chunks")
    op.drop_index("ix_document_chunks_document_id", table_name="document_chunks")
    op.drop_table("document_chunks")
    op.drop_table("document_index_states")
