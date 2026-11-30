# 0028. One answering path: the model decides, the backend enforces citations

- **Status:** Accepted (Martin, 2026-11-28). Superseded in part by 0029:
  a grounded answer is also stored with every document the model was
  given, not only the cited ones, and hidden once any of them is revoked.
  Superseded in part by 0032: the prompt asks for the user's own figures in
  an uncited sentence and the sources' figures, as written, in cited ones;
  a refused reply records a reason code for diagnostics, without changing
  the checks.
  Superseded in part by 0033: each search is checked against the threshold
  on its raw similarity, then the search with the previous question is
  ranked with a provisional discount of 0.05, so the previous topic no
  longer outranks the new question's own evidence unless clearly more
  similar
- **Date:** 2026-11-23
- **Supersedes:** 0026; in part 0022 and 0024. The amendment to
  specification decisions 42 and 44 proposed in 0026 is still pending
  approval.

## Context

0026 chose each message's path with a deterministic router: word lists
and phrase openings, in Spanish and English only. Manual testing showed its
limits: a Spanish general question after a document answer was refused,
every new phrasing or language needed new words, and a message needing both
general knowledge and the documents got no general part. A temporary fix
(Spanish detection and Spanish refusal texts) added more language-specific
rules. Martin asked for natural conversation in any language, follow-ups,
topic switches and mixed questions, with the existing security controls and
without extra model calls, agent frameworks or new dependencies.

The travel-budget failure reported in the same testing was not a retrieval
fault: no indexed document contains a travel budget (the document that
probably did is soft-deleted and has no chunks), and the refusals were
correct.

## Decision

- **Retrieve, then one model call, for every message**
  (`ai/application/ask_question.py`). When the caller has authorized
  documents, the existing secured retrieval runs first: authorized ids from
  the Documents retrieval rule (0027), hybrid search, reranker port,
  evidence threshold, at most 6 sources and 12,000 characters. In a
  conversation the question is searched alone and after the previous
  question, and the results are merged, so follow-ups keep their topic and
  topic changes are not held back; both searches get the same authorized
  ids, and codes are looked up only in the search with the new question
  alone (the other is semantic only).
- **Ordering and selection.** The merged chunks are ordered by
  `EvidenceOrderReranker`: an exact code match first, then cosine
  similarity, highest first; ties keep their retrieval order. Similarity is
  used because it compares chunks found by different searches, while each
  search's rank does not. This is evidence-based ordering, **not semantic
  reranking**: it reads no text and adds no relevance judgement; a
  model-based reranker can replace it behind the existing `Reranker` port.
  Selection then takes chunks in that order up to 6 sources and 12,000
  characters, skipping a chunk that no longer fits rather than stopping at
  it (with chunks of at most 1,200 characters the budget cannot bind today;
  it would if chunking or the source limit changed).
  The model then gets the conversation the caller may still see (0024), the question and the sources, or "(none
  found)". No document text is sent when nothing is relevant or the caller
  has no documents (then nothing is embedded either).
- **The model decides and marks its reply** with one of:
  - `GENERAL` — not about the organization; answered from general
    knowledge; the prompt forbids using the sources or stating anything
    about the organization;
  - `DOCUMENTS` — answered from the sources, every statement from a source
    cited; general explanations may be added without citations;
  - `NOT_FOUND` — about the organization, but the sources do not answer it;
    the model says so briefly, in the user's language, without guessing.
- **The backend checks every reply** (`interpret` and `ground` in
  `ai/domain/answers.py`) before it is shown. The checks look only at
  *specifics*: numbers compared by value (digits of any script; "3.5" and
  "35" differ, "1,000.50" and "1.000,5" are equal), codes written in Latin
  letters and digits (`STOCK-DELTA-6419`), emails and links, and passages
  of 8 or more words copied from a source. Specifics the user wrote in this
  conversation may be repeated in uncited sentences, general replies and
  "not found" replies, but never count as support for a cited sentence.
  Any failure replaces the whole reply
  with the fixed refusal text; nothing is silently removed. Replies are
  read sentence by sentence, line by line, without list numbering ("1. ",
  "- "); a sentence also ends at a Chinese or Japanese full stop without a
  space; a citation written after the full stop ("… euros. [1]") belongs
  to the sentence before it.
  - `DOCUMENTS`, and any reply without an exact mark (so a malformed or
    manipulated reply cannot skip the checks), is grounded only if it cites
    at least one source, cites no source that was not provided (any invalid
    number refuses the whole answer), every number and code in each cited
    sentence appears in the sources that sentence cites, whatever the user
    wrote, so a figure from a leading question ("is it 99,999?") cannot be
    confirmed with a citation (grouped citations such as `[1, 2]` count
    every source they name), and no uncited sentence
    holds any number or code the user did not write, or a copied passage.
    Uncited general explanations without figures or codes are allowed, so
    mixed answers stay natural.
  - `GENERAL` is shown as `mode: "general"`, never grounded, never with
    sources, citation markers removed, and refused if it contains specifics
    from the sources (numbers of two or more digits, codes, links, copied
    passages).
  - `NOT_FOUND` is shown in the model's own words only if it is at most 300
    characters and two sentences, with no citation, link, number or code
    beyond what the user wrote; otherwise the fixed text.
  - An empty reply becomes the fixed refusal.
- **Keyword search looks for codes only**
  (`knowledge_repository.keyword_query`): the full-text side of hybrid
  search uses only the question's codes and plain numbers of three or more
  digits, as exact phrases joined with OR (`websearch_to_tsquery`), and is
  skipped when there are none. PostgreSQL splits a hyphenated code into
  parts; the exact phrase still matches it in any case and rejects near or
  partial codes. Numbers written with separators are left out. Authorization
  filtering is unchanged.
- **Revoked documents (decision 60):** an answer that is not grounded is
  stored with every source the model was given. They are never shown, but
  the answer is hidden, and no longer sent to the model, as soon as one of
  them is not accessible, because it may draw on them without citing.
- **Language:** no language-specific code. The prompt asks for the language
  of the user's latest message; Gemini embeddings are multilingual, so a
  question in one language retrieves documents written in another.
- **Removed:** the router and its word lists (`ai/domain/intent.py`), the
  separate general path and prompt (`ai/application/general_answer.py`,
  `general_history`), the `NO_ANSWER` sentinel, and the temporary Spanish
  detection and Spanish texts.
- **Unchanged:** authentication, the retrieval authorization, the OpenAI
  evidence threshold (Gemini's: see Consequences), prompt-injection fencing,
  conversation ownership, the per-user rate limit, `ai.ask` audit events
  without question text, error handling, the API contract (`mode`,
  `grounded`, `sources`) and the database schema.

## Consequences

- Whether a message is about the organization is now the model's judgement,
  not a deterministic rule. What stays deterministic: the model only ever
  receives authorized text; nothing is shown as sourced unless it cites
  only provided sources; the numbers and codes of a cited sentence must be
  in the sources it cites; an organization answer shows no uncited number
  or code; a general or "not found" reply shows no number, code, link or
  copied passage taken from the sources.
- **The checks reduce risk; they do not guarantee that company information
  cannot leak, and they are not semantic grounding.** They compare
  specifics only, never meaning. Not detected:
  - paraphrased or translated facts ("las excepciones las aprueba la jefa
    de operaciones de personas" from an English source);
  - numbers written as words ("fourteen days");
  - single-digit numbers in a general reply;
  - copied phrases shorter than 8 words;
  - names, roles, places and other facts without digits or codes;
  - a non-numeric claim inside a cited sentence ("the limit is 15,000 euros
    and the CEO must approve it [1]" is grounded if source 1 holds 15,000,
    whatever it says about the CEO), including a figure whose meaning
    differs from the source's (the same number for another thing);
  - uncited non-numeric claims in an organization answer ("hotels must be
    booked through the travel desk");
  - company facts the model invents without figures or codes, in any kind
    of reply.
  - a figure the user wrote, confirmed in an uncited sentence while another
    sentence carries the citation ("Yes, the limit is 99,999 euros. Travel
    is covered by the policy [1]." is grounded). Kept on purpose, so a
    correction such as "99,999 euros is not correct." stays possible; known
    limitation (2026-11-28).

  Against these, only the prompt, the "not from your documents" label on
  general replies, and hiding an answer after a revocation remain.
- **Number reading, known ambiguities:** a lone separator followed by
  exactly three digits ("1.500", "1,500") is read as a thousands separator
  (1500), as Spanish and English write amounts; a decimal written that way
  ("1.500" for 1.5) would be misread. A minus sign is not part of the value
  ("−2,480" equals "2,480"), since signs are often written as words. Two
  numbers separated only by a space match as one when the first has at most
  three digits and the second exactly three ("4 100").
- **Known false refusals:** an abbreviation ends a sentence ("… 15,000
  euros, i.e. the cap [1]."), so a figure before it counts as uncited and
  the answer is refused; no abbreviation lists are kept, since they would
  be language-specific. Inline numbering that is not a list marker ("Step
  2: …"), a general figure in a mixed answer ("ISO 9001 dates from 1987"),
  an unusually formatted figure, or one forgotten citation also refuse the
  whole answer, as does a correction or a year the user gave written inside
  the cited sentence ("No, it is not 99,999 but 15,000 euros [1].", "For
  2027 the limit is 15,000 euros [1].").
- The model is called even without evidence (0022 said "no evidence → a
  refusal without calling the model"), so general questions can be
  answered. It then receives no document text.
- Every message from a user with documents costs one embedding call (two in
  a conversation), including greetings, and its text goes to the embedding
  provider; with the Gemini free tier, synthetic data only (0025).
- **The evidence threshold belongs to the embedding provider**
  (`EmbeddingProvider.min_similarity`), since each model has its own
  similarity scale: **Gemini 0.60, provisional**; OpenAI 0.30, the original
  value of 0022, still uncalibrated. Gemini's value comes from one
  calibration run (2026-11-23; 24 synthetic questions over the 3 indexed
  synthetic documents: 12 relevant in four languages, 8 irrelevant or
  absent facts, 1 general question near the documents' topic, 3 follow-up
  scenarios). No relevant fact was missed up to 0.65; the first miss came at
  0.68 (a German question whose best relevant chunk scored 0.659).
  Irrelevant questions received chunks at 0.30–0.50 in 9 of 9 cases, at
  0.60 in 3 (two absent company facts and the topic switch below), at 0.65
  in 1. The highest standalone irrelevant similarity was 0.643. 0.60 was
  approved (Martin, 2026-11-26) as a provisional value, **not a definitive
  production threshold**: the dataset is small and synthetic, and the value
  must be reassessed with a broader evaluation set, and measured for OpenAI
  before it is changed there.
- **Known limitation, for a future review — topic switches:** in a
  conversation the question is also searched after the previous question,
  so after a change of topic that search still finds the previous topic's
  chunks, whatever the threshold (in the calibration, "¿Cuál es la capital
  de Australia?" after the stock-code question received an inventory chunk
  at 0.724). They are authorized, the model is told not to use them in a
  general reply, the checks above apply, and the answer is hidden if one of
  them is revoked; but they cost tokens and widen what an uncited reply
  could draw on. Not addressed in this change.

  Why retrieval does not filter them: a genuine follow-up and a change of
  topic look the same to the signals retrieval has. In both, the previous
  topic's chunks are much more similar to the search that includes the
  previous question than to the new question alone (follow-up "¿y si no
  cumplo ese plazo?": 0.776 with the previous question, about 0.63 for the
  best chunk found by the question alone; switch to "capital de
  Australia": 0.724 against 0.53). For a follow-up those chunks are the
  right ones; for a switch they are not. Telling them apart means judging
  whether the message continues the topic, which the model does in its one
  call; deterministic alternatives were rejected: searching with the
  previous question only when the new one finds nothing loses follow-ups
  whose own search finds weak, unrelated matches above the threshold;
  giving the new question's chunks priority can push a vague follow-up's
  context out; a fixed cap on chunks from the previous question is
  arbitrary. A possible future signal is topic continuity, the similarity
  between the new and the previous question, which costs one more
  embedding per follow-up and needs its own threshold, measured and
  calibrated on a broader set of follow-up and switch conversations before
  any use.
- An answer not grounded may now be hidden after a revocation even when it
  did not use the revoked document (it was only in its context): this errs
  towards hiding.
- Conversations stored before this change keep their answers as they were.

## Alternatives considered

- **Keep extending the router's word lists:** deterministic, but never
  covers every language or phrasing, and grows with each failure.
- **A separate model call to classify the message before answering:**
  flexible, but doubles cost and latency for every message.
- **Always answer from the documents only:** safe, but no general
  conversation, which 0026 already rejected.
- **Let the model write every refusal:** language-neutral, but an uncited
  `DOCUMENTS` reply could contain invented facts; the fixed text is kept for
  replies that fail the citation check.
