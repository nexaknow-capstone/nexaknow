# 0032. Heading-aware chunking, citation phrasing and answer diagnostics

- **Status:** Accepted (Option A chunking, the prompt instruction and the
  restricted logging approved by Martin, 2026-11-29)
- **Date:** 2026-11-29
- **Supersedes:** in part 0022 (how documents are chunked) and 0028 (the
  wording of the answering prompt; refusals now record a reason)

## Context

Testing with a synthetic leave policy showed correct answers being refused
by the grounding checks (0028), for two reasons found in the stored answers
and replayed against the real chunks and `ground()`:

- **Chunk boundaries cut headings off their content.** Chunks were packed
  from paragraphs without regard to structure (0022), so a heading or a
  lead-in line ("…where any of the following applies:") could end one chunk
  while its rules started the next. In the policy, the heading
  "5.3 Secondary approval" ended one chunk and its table started the next,
  so an answer citing the table with "according to section 5.3" was refused:
  `5.3` was not in the cited chunk, and the user's own text never supports a
  cited sentence (G1). Plain-text documents had no section locations, and
  `pypdf` returns a PDF page's lines separated by single line breaks, so a
  page read as one paragraph and its headings could not be seen.
- **The model put the user's figures in cited sentences.** For "16
  consecutive days during a peak period", a reply such as "A 16-day request
  needs Head of Department approval [1]" is refused because the policy says
  "15 or more", not 16. The validator is right (G1); the phrasing was not.

When an answer was refused, nothing recorded why: the stored text is the
fixed refusal, and the backend had no logging configuration, so a refusal
could not be told apart from a truncated or empty reply.

## Decision

- **Heading-aware chunking** (`knowledge/domain/chunks.py`):
  - A numbered heading is a short line or paragraph ("5.3 Title",
    "5.3. Title", "2. Title" or "SECTION 5 …"), at most 120 characters,
    without a final full stop or dot leaders, whose next word does not start
    in lower case (so "2.0 days per month" and "1 September 2026" are not
    headings).
  - A heading, a rule line or a lead-in ending with ":" never ends a chunk:
    it moves to the next chunk and replaces the overlap. A chunk that opens
    with a heading takes no overlap from the previous section. A chunk that
    continues a section starts with that section's heading.
  - A chunk without a location of its own gets `section x.y` from the
    heading where it starts (plain text); PDF pages, Word headings, sheets
    and slides keep their locations.
  - Text without headings or lead-ins is chunked exactly as before; the
    limits are unchanged (1200 characters, 150 overlap, 400 chunks).
- **PDF headings** (`_pdf` in the text extractor): each heading line gets a
  paragraph of its own; other lines are left as they are. Pages after the
  first are marked as continuing the previous page, so a section keeps its
  heading across pages; a Word section, sheet or slide never inherits the
  previous segment's heading. Line-level detection is limited to PDF so a
  table of contents written one heading per line in a text file is not taken
  as headings.
- **Citation phrasing** (the answering prompt, 0028): "In a sentence with a
  citation, state only what the cited sources say, with their figures exactly
  as written. Put the user's own figures or circumstances in a separate
  sentence without a citation. Do not calculate new figures: state the rule
  and say whether the user's case meets it." This is the shape `ground()`
  already accepts; `ground()`, `_specifics`, `_takes_from` and G1 are
  unchanged.
- **Restricted answer diagnostics:** a refused reply carries a `Rejection`:
  a reason code (`empty_reply`, `no_citation`, `unknown_source`,
  `cited_sentence_unsupported`, `uncited_sentence_specifics`,
  `uncited_sentence_from_source`, `not_found_not_plain`,
  `general_from_source`), counts per kind (number, code, link, passage) and
  the sentence position. The checks decide exactly as before. One log line
  per answer (mode, grounded, sources given and cited, reason, kinds,
  sentence) and one per completion (`finish_reason`, completion and
  reasoning tokens) go to the logger `app.ai.diagnostics`, the only logger
  given an INFO handler; every other log is unchanged. Never logged:
  questions, answers, figures, document text or names, prompts, user or
  document ids.

## Consequences

- The chunking takes effect only for documents indexed or reindexed after
  this change; existing chunks stay as they were. Reindexing is a separate,
  deferred decision. On the three synthetic documents, chunks go from 36 to
  33, 33 to 31 and 34 to 40 (PDF), and no chunk ends on a heading or
  lead-in.
- Heading words now appear in more chunks, which shifts similarities; the
  provisional evidence threshold (0.60, 0028) should be checked again after
  a reindex.
- Heading detection is a heuristic: a PDF table of contents without dot
  leaders, or a wrapped line that starts like a numbered heading, can be
  taken as a heading. The effect is limited to chunk boundaries and the
  heading a chunk repeats; access control and retrieval filtering are
  unaffected. A heading wrapped onto two PDF lines is detected by its first
  line only; scanned PDFs without a text layer are unchanged.
- Answers about the user's own case become two sentences (the user's case,
  then the cited rule), and the model no longer computes results such as a
  remaining balance. If it ignores the instruction, the reply is refused as
  before.
- The two diagnostic lines are not joined by a request id; with one backend
  process they appear together, but concurrent requests can interleave.

## Alternatives considered

- **A targeted rule only** (a heading or lead-in never ends a chunk): fixes
  the confirmed case with less code, but leaves continuation chunks without
  their heading and plain text without section locations.
- **Line-level heading detection for every format:** would split a table of
  contents in a text file into fake headings; limited to PDF instead.
- **Accepting the user's figures in a cited sentence next to a source
  figure:** breaks G1 ("The 2026 bonus is 99,999 [1]" would pass).
- **Recognising threshold phrases ("15 or more") to accept "16":**
  language-specific parsing, contrary to the language-neutral checks of
  0028.
- **Logging the unsupported figures themselves:** a figure can be
  confidential, and a hash of a number can be guessed back; only kinds and
  counts are logged.
- **Printing all application INFO logs:** would also start printing
  existing worker messages; only the diagnostics logger prints INFO.
