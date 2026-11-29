# 0022. Knowledge ingestion, retrieval and the Copilot

- **Status:** Accepted (provider and dependencies approved by Martin,
  2026-10-25). Superseded in part by 0027 (which documents the Copilot may
  retrieve) and 0028 (answers: the model is called even without evidence,
  the evidence threshold belongs to the embedding provider, keyword search
  looks for codes only, a citation to a source that was not provided
  refuses the whole answer, and every reply is checked before it is shown).
  Superseded in part by 0032: chunking keeps numbered headings and lead-in
  lines with their content, repeats a section's heading in its continuing
  chunks and gives plain-text chunks a section location
- **Date:** 2026-10-25

## Context

The Copilot screen used a browser mock that invented answers and sources
and decided access in the browser. The specification requires RAG over the
authorized corpus (§7–8: hybrid retrieval → reranking → threshold → context
selection → LLM → answer with sources), no fabricated answers, prompt
injection protection (decision 82), pgvector, provider abstractions with
OpenAI as the initial provider, and controlled AI cost (§18). Exact model
versions are left to implementation time.

## Decision

- **Knowledge module** (`backend/src/app/knowledge`), migration 0006:
  `document_chunks` (text, location, `vector(1536)` embedding, generated
  `tsvector` with the `simple` configuration; HNSW and GIN indexes) and
  `document_index_states` (queued, indexing, indexed, failed,
  not_indexable). Both cascade away with their document.
- **Ingestion:** only approved, not deleted documents. Text is extracted
  from PDF (pypdf, per page), DOCX (python-docx, per heading, tables), XLSX
  (openpyxl, cached values only, never formulas), PPTX (python-pptx, per
  slide), TXT and CSV. Chunks of at most 1200 characters on paragraph
  boundaries with 150 characters of overlap; at most 400 chunks and 600,000
  characters per document. Unreadable or too large: `not_indexable`;
  provider outage: `failed`, retried. An in-process indexer
  (`KNOWLEDGE_INDEXING_ENABLED`, off by default) does nothing while no
  provider is configured; Super Admins can reindex.
- **Providers:** `EmbeddingProvider` and `ChatModel` ports with OpenAI
  adapters; `OPENAI_API_KEY`, `OPENAI_EMBEDDING_MODEL` (default
  `text-embedding-3-small`, asked for 1536 dimensions) and
  `OPENAI_CHAT_MODEL` (required, no default) come only from the
  environment. Without them the API and screen say "not configured".
- **Retrieval is authorized by Documents:** the ids come from the Documents
  listing rule (`list_for` + `is_listed_for`) restricted to approved, not
  deleted documents; the search SQL re-checks approved and not deleted.
  Hybrid search: cosine similarity and full-text, fused by reciprocal rank;
  a `Reranker` port keeps that order for now. Evidence threshold: a keyword
  match or similarity ≥ 0.30; at most 6 sources and 12,000 characters.
- **Answers (`POST /ai/ask`):** no evidence → a refusal without calling the
  model. Retrieved text is escaped and fenced in `<source>` blocks marked
  as untrusted; the system prompt forbids following instructions inside
  them. An answer is shown as grounded only if it cites a provided source;
  otherwise it becomes a refusal; invented citation numbers are removed.
  Sources link to the real document (downloaded with the same
  authorization). No relevance numbers are shown.
- **Limits and audit:** 20 questions per user per hour by default
  (`AI_QUESTIONS_PER_HOUR`); questions are audited as `ai.ask`
  success/failed without the question or answer text.

## Consequences

- Five new dependencies (pypdf, python-docx, openpyxl, python-pptx,
  openai). pgvector is in the existing PostgreSQL image.
- Live answers need Martin's OpenAI key and a chosen chat model; all tests
  use deterministic test doubles and never reach OpenAI.
- Pending: chat history (ChatSession/Messages, decision 49), a model-based
  reranker, usage/cost indicators, scanned PDFs (no OCR), evaluation set.

## Alternatives considered

- **Pre-filtering in the vector index only:** would duplicate the access
  policy in Knowledge; the Documents rule is reused instead.
- **A `pgvector` Python package:** not needed; a small column type is used.
- **Calling the model even without evidence:** invites made-up answers.
