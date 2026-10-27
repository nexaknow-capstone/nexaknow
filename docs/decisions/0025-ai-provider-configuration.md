# 0025. AI provider configuration and Gemini for free-tier testing

- **Status:** Accepted (provider, models, configuration and dependency
  approved by Martin, 2026-10-26)
- **Date:** 2026-10-26

## Context

The Copilot and indexing used OpenAI only (0022). The team wants to test the
real RAG flow at no cost, using Google's Gemini API free tier for both
answers and embeddings, without changing the retrieval architecture or the
`vector(1536)` column. The specification requires provider abstractions
(sections 7 and 34) and the security rules forbid sending secrets anywhere
but their service.

Google's documentation, checked on 2026-10-26:

- `gemini-3.5-flash-lite`: stable, free of charge on the free tier, and
  recommended for new projects; the 2.5 models are limited to accounts that
  used them before.
- `gemini-embedding-2`: the only embedding model the pricing page lists as
  free. It accepts an output size (1536 is a recommended value), normalizes
  reduced sizes itself, takes the retrieval task as a text prefix instead of
  `taskType`, and blends several parts of one `Content` into one embedding.
- Free tier: content is used to improve Google's products and may be read
  by human reviewers; "Do not submit sensitive, confidential, or personal
  information to the Unpaid Services"; in the EEA, Switzerland and the UK
  only paid services may be offered to users.

## Decision

- **`AI_PROVIDER`** selects the provider: `openai` (default, unchanged, with
  the existing `OPENAI_*` settings) or `gemini`. Any other value turns AI
  features off rather than guessing.
- **Gemini settings:** `GEMINI_API_KEY` (one secret for both uses),
  `GEMINI_CHAT_MODEL` and `GEMINI_EMBEDDING_MODEL` (required, no defaults),
  `GEMINI_REASONING_EFFORT` (`minimal` by default; `low`, `medium` or `high`;
  anything else keeps Gemini off). Incomplete settings mean "not
  configured", as before.
- **Answers:** the existing `OpenAIChat` adapter, pointed at Google's
  OpenAI-compatible endpoint. The URL is fixed in code, so the key can only
  go to Google. Prompts, grounding, citations, the 700-token answer limit,
  timeout and error handling are unchanged; `reasoning_effort` is added for
  Gemini only, because Gemini 3 models always think and the thinking counts
  against the answer limit.
- **Embeddings:** a new `GeminiEmbeddings` adapter calls the native
  `batchEmbedContents` endpoint with `httpx` (now a declared runtime
  dependency): one `Content` per text, `output_dimensionality: 1536`, at
  most 50 texts per request, the key in the `x-goog-api-key` header, no
  redirects. Documents are prefixed `title: none | text: ` and questions
  `task: search result | query: ` (Google's guidance; no file name is
  sent). `EmbeddingProvider` gained `embed_query`, used for questions;
  OpenAI embeds both the same way as before.
- **Strict validation:** a vector is used only if it has exactly 1536
  finite numbers and a non-zero norm; it is then scaled to length 1. Wrong
  sizes are never truncated or padded, no vector is ever made up, and one
  bad vector fails the whole request. Every provider problem (HTTP 400,
  401/403, 429, 5xx, timeout, network, malformed response) becomes
  `EmbeddingsUnavailable` with a fixed code, so the existing path applies:
  the document is "failed" and retried up to 10 times, and nothing partial
  is stored. Logs carry only the code, never the key, headers or text.
- **Data:** no schema change. Changing provider or embedding model after
  documents are indexed requires reindexing all of them ("Prepare for the
  Copilot again"), because vectors from different models are not
  comparable; on 2026-10-26 `nexaknow` held no chunks.
- **Privacy:** the Gemini free tier is for synthetic test documents and
  questions only. With Gemini embeddings, the full text of every indexed
  document goes to Google, in addition to each question, its retrieved
  context and recent conversation turns.

## Consequences

- No live call has been made; the integration is covered by offline tests
  with test doubles. The manual live test is in
  `docs/runbooks/openai-integration-test.md`.
- Unverified until the live test: the dimension field. Google's embeddings
  guide shows top-level `output_dimensionality` for `gemini-embedding-2`,
  while the API reference marks that field deprecated in favour of
  `embedContentConfig`. If Google ignores it, the size check rejects the
  vectors and indexing fails visibly; any other request format needs a new
  approval. Also unverified: the batch limit (none documented), and whether
  the compatible endpoint applies `max_completion_tokens` and
  `reasoning_effort` as expected for `gemini-3.5-flash-lite`.
- Free-tier quotas are not published (they are shown in AI Studio); a 429
  leaves documents "failed" and the Copilot "temporarily unavailable".
- Pending: recording which model produced each vector, so a provider
  change cannot mix vectors without a manual reindex.

## Alternatives considered

- **Reusing `OPENAI_*` with Google's base URL:** a Gemini key in a variable
  named for OpenAI, and the base URL configurable, so the key could be sent
  elsewhere.
- **Gemini embeddings through the OpenAI-compatible endpoint:** Google does
  not document that it honours `dimensions`.
- **`gemini-embedding-001`:** supports `taskType` but is not listed as free.
- **Local embeddings (bge-m3):** keep document text local, but need a
  migration to `vector(1024)` and a local model server; not chosen for now.
