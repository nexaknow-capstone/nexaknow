# 0033. Weighted merge of the conversation search

- **Status:** Accepted (Approach A and the provisional discount of 0.05
  approved by Martin, 2026-11-30)
- **Date:** 2026-11-30
- **Supersedes:** in part 0028 (how the two searches of a conversation are
  merged and ordered)

## Context

In a conversation, the question is searched twice (0024, 0028): alone, and
after the previous question (semantic only, codes from the new question
alone). The results were merged by keeping each chunk's higher similarity,
whichever search found it, ordered by `EvidenceOrderReranker` (code match
first, then similarity), checked against the evidence threshold (0.60 for
Gemini) and cut to 6 sources.

After the reindex with heading-aware chunking (0032), the synthetic leave
policy was traced for "Who approves annual leave requests?" (2026-11-30,
local, synthetic documents only):

- **New conversation:** 5 of 5 answers grounded and correct. The approval
  steps (chunk 8, 0.767) and section 5.3 (chunk 11, 0.759) ranked 1st and
  2nd.
- **After a carryover question:** 0 of 5. The search alone was identical,
  but the search with the previous question lifted carryover chunks above
  the answer: chunk 30 from 0.729 to 0.814, chunk 5 from 0.733 to 0.783, and
  chunks 17 (0.796) and 18 (0.783), found only by that search. Section 5.3
  fell to 7th, outside the 6 sources, and the model replied that it could
  not find the answer.

0028 had considered and rejected giving the new question's chunks priority,
because it "can push a vague follow-up's context out": a genuine follow-up
such as "¿y si no cumplo ese plazo?" finds its topic only with the previous
question (0.776), while its own best match was about 0.63.

## Decision

- **Each search is checked against the threshold first, on its raw
  similarity.** What counts as evidence is exactly as before: a chunk passes
  if it matches a code of the new question or if either search found it at
  or above the provider's threshold.
- **Then the previous question's results are discounted, for ordering
  only.** A chunk ranks by `max(similarity to the new question, similarity
  with the previous question − 0.05)`. A chunk found by both searches is
  kept once with the better of the two. Code matches still come first; ties
  keep their retrieval order.
- **The discount is provisional: 0.05** (`HISTORY_DISCOUNT` in
  `ai/application/ask_question.py`). The recorded failure needs at least
  0.03 to send section 5.3; with 0.05 it ranks 3rd (8, 30, 11, 28, 17, 29).
  The follow-up in 0028 keeps its context up to a discount of about 0.14.
- **Unchanged:** the number of candidates and of sources, the evidence
  threshold, the character budget, chunking, embeddings, the SQL, the
  prompt, the grounding checks and G1, authorization (both searches get the
  same authorized ids from the Documents retrieval rule), audit, what is
  stored with an answer (0029, 0030) and the API.

## Consequences

- The previous topic outranks the new question's own evidence only when it
  is more than 0.05 more similar. In the recorded case two carryover chunks
  (30 and 17) still take places in the 6 sources, next to the answer.
- Ranking alone was not the whole failure: in the original conversation the
  model was given chunk 8 and still replied NOT_FOUND. The effect on answers
  must be measured live (both conversations, the existing regression set,
  genuine follow-ups, topic switches, references such as "those conditions"
  and misleading history) before this value is relied on.
- 0.05 rests on two measurements on synthetic documents. A follow-up whose
  own weak matches come within 0.05 of its previous topic loses some of that
  context. The value should be reassessed with the broader evaluation set
  (FUTURE_DECISIONS FD-05) and measured again before it is used with another
  embedding provider, whose similarity scale differs (0028).
- The similarity the reranker sees for a chunk from the previous question's
  search is the discounted one. It is never shown to users or stored.
- Topic switches (0028, known limitation) are unchanged: when the new
  question finds nothing above the threshold, the previous topic's chunks
  are still sent.
- No extra provider calls, database queries or cost.

## Alternatives considered

- **Strict priority for the new question** (0028's rejected idea): fixes
  the case but pushes out a vague follow-up's context whenever its own weak
  matches pass the threshold. The discount is a margin, not a priority.
- **Weighted rank fusion** of the two searches: in the replay, section 5.3
  fell to 9th, because rank fusion favours chunks found by both searches and
  5.3 was found by the new question alone.
- **Reserved slots** (for example 4 for the new question and 2 for the
  previous one): rejected in 0028 as arbitrary; it ignores relevance and
  limits a genuine follow-up's context to a fixed number of chunks.
- **Using the previous question only when it is needed** (topic
  continuity, rewriting the question with the model, or word lists): needs
  a calibrated signal (FD-05), an extra provider call and a new prompt, or
  language-specific rules contrary to 0028. Left for the broader evaluation.
