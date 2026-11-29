# 0024. Conversation history

- **Status:** Accepted (storing cited document ids approved by Martin,
  2026-10-26). Superseded in part by 0028: an answer that is not grounded
  also stores, never shown, the documents it was given and is hidden once
  any of them is no longer retrievable; a follow-up is searched both alone
  and after the previous question, with codes from the new question only.
  Superseded in part by 0029: every answer stores every document the model
  was given, the cited ones marked, and is hidden once any of them is no
  longer retrievable; only cited documents are shown.
  Superseded in part by 0030: an answer is also hidden once a document
  behind an earlier answer sent to the model with it is no longer
  retrievable
- **Date:** 2026-10-26

## Context

The Copilot (0022) answered one question at a time and kept nothing. The
specification requires conversation context within a conversation, history
stored in PostgreSQL as ChatSession and Messages, conversations the user
can delete with the deletion audited (section 9; decisions 47–49). It also
requires that historical content tied to a source the user can no longer
access is hidden when reopened (decision 60), that old conversation content
is not retrieved automatically (decision 79), and a strict context limit
for long conversations (decision 139). Section 24 records that exact
message-to-source links are not a permanent dependency.

## Decision

- **Storage (migration 0008):** `chat_sessions` (id, user_id, title from
  the first question, created and updated times) and `chat_messages`
  (session, position, speaker, text, grounded, sources). An answer's
  `sources` holds only `{number, document_id, location}`: which documents
  it cited, never their text or excerpts. Messages cascade with their
  conversation. Owned by the AI Assistant module.
- **Ownership:** a conversation belongs to the user who started it. Nobody
  else, including a Super Admin, can list, open, continue or delete it;
  each attempt answers 404 (existence is not revealed) and is audited as
  `ai.conversation_read` or `ai.conversation_delete` denied.
- **Hidden answers (decision 60):** when a conversation is reopened, an
  answer is visible only if every document it cited is still retrievable
  for the reader now (the Documents listing rule, approved and not deleted,
  as for retrieval in 0022). Otherwise the API returns it as `hidden` with
  no text and no sources, and the screen says so. The user's own questions
  stay visible. Sources of visible answers are rebuilt from the ids with
  the current file name; excerpts are not shown again.
- **Follow-up questions (decisions 47, 79, 139):** `POST /ai/ask` takes an
  optional `conversation_id`. The last 6 messages, at most 4,000
  characters, go to the model in a `<conversation>` block that the system
  prompt marks as context only, never a source; the same visibility rule
  applies, so a revoked document's content is never sent again. Old
  citation markers are removed. Only the previous question is added to the
  semantic search text; keyword search and the evidence threshold use the
  new question. Answers must still cite the newly retrieved sources (0022).
- **What is stored when:** the question and the answer (or refusal) are
  stored together after the Copilot answers. If it is unavailable, nothing
  is stored. `ai.ask` audit events still record no text.
- **API:** `GET /ai/conversations` (own, most recent first, at most 50),
  `GET /ai/conversations/{id}`, `DELETE /ai/conversations/{id}` (204,
  audited `ai.conversation_delete`).

## Consequences

- Conversations persist until the user deletes them; no retention period
  is set (section 32 allows an "applicable retention policy", none is
  defined yet). Disabling a user (0023) keeps their conversations.
- Pending: summarizing older context (decision 139 allows it when useful),
  clarification questions (section 8), and conversation export.

## Alternatives considered

- **Storing nothing about sources:** simpler, but an old answer could not
  be hidden when its document is revoked, so decision 60 could not be met.
- **Storing excerpts with each answer:** would keep copies of document text
  outside the Documents lifecycle (a purged document would survive in chat
  history).
