# 0030. An answer depends on the earlier answers sent with it

- **Status:** Accepted (design approved by Martin, 2026-11-29)
- **Date:** 2026-11-29
- **Supersedes:** in part 0024 (what hides an answer) and 0029 (what an
  answer's `sources` holds)

## Context

Decision 60 requires historical content tied to a document the user can no
longer access to be hidden. Since 0029 an answer is stored with every
document the model was given and hidden once any of them is revoked. But a
follow-up's prompt also holds earlier answers, in the `<conversation>`
block (0024). Their text may repeat or paraphrase documents that are not
among the follow-up's own sources, and the grounding checks (0028) compare
a general reply only with the current sources, so even a figure can be
repeated. When such a document was revoked, the earlier answer was hidden
but the follow-up stayed visible and was still sent to the model as
history (independent S4 review, finding M1).

## Decision

- **Direct and inherited dependencies:** an answer's direct dependencies are
  the documents the model was given for it (0029). Its inherited
  dependencies are all the dependencies, direct and inherited, of every
  assistant message in the history actually sent to the model with it:
  the list `history_for_model` returns, after the visibility filter and the
  `_recent` window, which `ask_in_conversation` passes to the model and
  inherits from (`inherited_from`). User messages pass on nothing. Each
  answer stores its complete set, so dependencies are transitive without
  reading older messages.
- **Every answer inherits:** grounded, general, "not found" and refused
  answers alike.
- **Visibility checks every dependency** (`Message.visible_to`, through
  `Message.dependencies`): an answer is shown, and sent to the model as
  history, only while all its direct and inherited documents are
  retrievable for the reader. A hidden answer is never sent, so it passes
  nothing on.
- **Inherited documents are never sources:** they have no number, are never
  shown and never cited. Source numbering and the `cited` flag (0029) are
  unchanged; the API still shows only cited sources.
- **Storage, no migration:** an inherited document is an entry
  `{"kind": "inherited", "document_id"}` in the existing
  `chat_messages.sources` JSONB array, after the numbered entries and sorted
  by id. An entry without `kind` is a numbered source; an entry with any
  `kind`, known or not, is read as a dependency only, so it is checked for
  access and never shown. A document that is also a direct source is
  stored only as its numbered entry.
- **Unchanged:** retrieval, the prompt, `interpret` and `ground`, the API
  contract, authorization and RBAC.

## Consequences

- One revocation hides every later answer that saw its content, directly
  or through other answers, within an unbroken conversation; after a topic
  switch, answers still in the window are inherited too. This errs towards
  hiding; the screen says why an answer is hidden.
- Answers stored before this decision have no inherited dependencies: one
  that drew on an earlier answer is not hidden when that answer's
  documents are revoked. Accepted because those conversations are to be
  deleted; no conservative hiding is applied to them.
- A user who copies an earlier answer into a new question is not tracked;
  that text is their own, written while they had access.
- A few more entries per answer, bounded by the distinct documents used in
  the conversation. No cap: a cap would let revoked content stay visible.
- Code from before this decision cannot read rows with inherited entries
  and fails with an error rather than showing them.

## Alternatives considered

- **Unnumbered source references** (an optional number and a kind on
  `SourceRef`): every reader would have to filter by kind, and a missed
  filter shows a dependency as a source.
- **An object in the column** (`{"sources", "inherited"}`): workable, but
  the column would hold two shapes.
- **A new column:** a migration for no extra protection; only one adapter
  reads the column.
- **Hiding everything after a hidden answer, computed when reading:** needs
  no storage and covers older conversations, but hides answers that never
  saw the hidden one.
- **Checking general replies against earlier answers' text:** catches
  repeated figures only, never a paraphrase.
- **Documenting the risk without fixing it:** leaves a confirmed path for
  revoked content to stay visible.
