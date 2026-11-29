# 0029. Every document given to the model is stored with its answer

- **Status:** Accepted (option C approved by Martin, 2026-11-29).
  Superseded in part by 0030: an answer also depends on the documents of
  the earlier answers sent to the model with it, stored as unnumbered
  entries
- **Date:** 2026-11-29
- **Supersedes:** in part 0024 (what an answer's `sources` holds) and 0028
  (which documents a grounded answer is stored with)

## Context

Decision 60 requires historical content tied to a document the user can no
longer access to be hidden. Under 0024 and 0028 a grounded answer was stored
only with the documents it cited, while an answer that was not grounded was
stored with every document the model was given. The model sees every
selected source, so a grounded answer could draw on an uncited one: the
grounding checks (0028) stop numbers, codes, links and copied passages from
an uncited source, but not a paraphrase. If that uncited document was later
revoked, the answer stayed visible and was still sent to the model as
history (RAG audit, finding S4).

Three options were compared: store every retrieved candidate (A), only the
cited documents (B, the behaviour until now), or every document actually
given to the model, with the cited ones marked (C).

## Decision

- **Every answer is stored with every document the model was given**: the
  sources selected for that question, at most 6. Each entry of
  `chat_messages.sources` (JSONB) is `{number, document_id, location,
  cited}`, one per source number. `cited` is true for the sources a grounded
  answer cites (`answer.sources`, grouped citations such as `[1, 2]`
  expanded), false for the others, and false for every source of a general,
  "not found" or refused answer.
- **Visibility checks every stored document**, cited or not
  (`Message.visible_to`): the answer is shown, and sent to the model as
  history, only while all of them are retrievable for the reader.
- **Only cited documents are shown** as a grounded answer's sources when a
  conversation is reopened (`to_message_response`); a new answer's response
  already lists only its cited sources. The flag is not part of the API.
- **No migration:** the existing JSONB column is reused. An entry without
  `cited`, written before this decision, is read as cited: such entries
  hold the cited documents of grounded answers, or the documents behind an
  answer that is not grounded, which is never shown with sources.
- **Unchanged:** retrieval, the grounding checks (`ground`, `interpret`),
  the prompt, the API contract, authorization and RBAC.

## Consequences

- Revoking any document the model was given hides the answer, even one it
  did not use: more legitimate answers are hidden after a revocation, and
  more so after a topic switch, whose context also holds the previous
  topic's documents (0028, known limitation). This errs towards hiding; the
  screen says why an answer is hidden.
- Grounded answers stored before this decision hold their cited documents
  only and cannot be completed: which documents they were given was never
  recorded. They keep the previous protection.
- A few more entries per answer (at most 6).

## Alternatives considered

- **Every retrieved candidate (A):** candidates that are not selected never
  reach the model, so storing them protects nothing more than C, while it
  hides far more answers (up to 24 candidates, below-threshold ones
  included) and needs the candidates passed through the use case.
- **Cited documents only (B):** the fewest hidden answers, but a paraphrase
  of an uncited, revoked document would stay visible.
