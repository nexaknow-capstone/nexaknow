import re
from dataclasses import dataclass
from enum import Enum

# chunking strategy (docs/decisions/0022, 0032): deterministic and testable.
# Text is split on paragraph boundaries into chunks of at most
# MAX_CHUNK_CHARS; a paragraph longer than that is cut on whitespace. Each
# chunk repeats up to OVERLAP_CHARS from the end of the previous chunk of the
# same segment, so a sentence cut at a boundary is still found whole. Every
# chunk keeps its location (page, sheet, slide or section) for citations.
# Numbered headings stay with their content: a heading or a lead-in line
# never ends a chunk, and a chunk that continues a section starts with its
# heading (docs/decisions/0032)
MAX_CHUNK_CHARS = 1200
OVERLAP_CHARS = 150
# cost control (specification §18): documents beyond this are not indexed
MAX_CHUNKS_PER_DOCUMENT = 400

# a numbered heading: "5.3 Secondary approval", "5.3. Approval", "2. Scope"
# or "SECTION 5 — APPROVAL"; whitespace, tabs included, is collapsed first
_HEADING = re.compile(r"SECTION\s+\d+\b.*|\d+(?:\.\d+)+\.?\s+[^\W\d_].*|\d+\.\s+[^\W\d_].*")
MAX_HEADING_CHARS = 120
# a line of "=====", "-----" or "_____", drawn under or above a heading
_RULE = re.compile(r"[=\-_]{5,}")
_EDGE_RULES = re.compile(r"^(?:[=\-_]{5,}\s*)+|(?:\s*[=\-_]{5,})+$")
_SECTION_NUMBER = re.compile(r"(?:SECTION\s+)?(\d+(?:\.\d+)*)")


# a piece of extracted text and where it came from, such as "page 3".
# continues: the text carries on from the previous segment, as a PDF page
# does, so a heading in effect at its end still applies here
@dataclass(frozen=True)
class Segment:
    text: str
    location: str | None = None
    continues: bool = False


# whether a line or paragraph is a numbered heading: short, without a final
# full stop or dot leaders (a table of contents), and the word after the
# number does not start in lower case, so "2.0 days per month" is not one
def is_heading(text: str) -> bool:
    line = " ".join(text.split())
    if not line or len(line) > MAX_HEADING_CHARS or line.endswith(".") or "..." in line:
        return False
    if not _HEADING.fullmatch(line):
        return False
    rest = line.split(" ", 1)
    return len(rest) == 2 and not rest[1][0].islower()


# a heading, a rule line or a lead-in ending with ":" belongs with what
# follows, so it never ends a chunk
def _sticky(unit: str) -> bool:
    return is_heading(unit) or bool(_RULE.fullmatch(unit)) or unit.endswith(":")


# "section 5.3" for a heading, as the location of a chunk that has none
def _section(heading: str | None) -> str | None:
    match = _SECTION_NUMBER.match(heading or "")
    return f"section {match.group(1)}" if match else None


@dataclass(frozen=True)
class Chunk:
    position: int
    content: str
    location: str | None


class DocumentTooLarge(Exception):
    pass


def _split_long(paragraph: str, limit: int) -> list[str]:
    pieces, current = [], ""
    for word in paragraph.split():
        if len(word) > limit:
            word_parts = [word[i:i + limit] for i in range(0, len(word), limit)]
        else:
            word_parts = [word]
        for part in word_parts:
            candidate = f"{current} {part}".strip()
            if len(candidate) > limit and current:
                pieces.append(current)
                current = part
            else:
                current = candidate
    if current:
        pieces.append(current)
    return pieces


# the paragraphs of a segment as chunking units. A heading keeps its own
# paragraph, without the rule lines drawn with it; any other paragraph is
# cut to fit, leaving room for the overlap tail and, when a section heading
# is in effect, for the heading a continuing chunk repeats. Text without
# headings is cut exactly as before
def _units(text: str, heading: str | None, max_chars: int, overlap: int) -> list[str]:
    units: list[str] = []
    for paragraph in text.replace("\r\n", "\n").split("\n\n"):
        normalized = " ".join(paragraph.split())
        if not normalized:
            continue
        bare = _EDGE_RULES.sub("", normalized).strip()
        if bare and is_heading(bare):
            units.append(bare)
            heading = bare
            continue
        room = len(heading) + 2 if heading else 0
        units.extend(_split_long(normalized, max_chars - overlap - 1 - room))
    return units


# a chunk's text: the overlap tail, then its units; a chunk that continues a
# section (it does not start with a heading) starts with that heading
def _render(heading: str | None, tail: str, units: list[str]) -> str:
    body = "\n\n".join(units)
    text = f"{tail} {body}".strip() if tail else body
    return f"{heading}\n\n{text}" if heading and not is_heading(units[0]) else text


def _last_heading(units: list[str], before: str | None) -> str | None:
    for unit in reversed(units):
        if is_heading(unit):
            return unit
    return before


def chunk_segments(
    segments: list[Segment],
    max_chars: int = MAX_CHUNK_CHARS,
    overlap: int = OVERLAP_CHARS,
    max_chunks: int = MAX_CHUNKS_PER_DOCUMENT,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    heading: str | None = None  # the latest heading, in document order
    pending: list[str] = []  # headings and lead-ins that ended the previous segment
    for index, segment in enumerate(segments):
        if not segment.continues:
            heading = None
        units = pending + _units(segment.text, heading, max_chars, overlap)
        pending = []
        # start: the heading in effect where the current chunk begins
        current: list[str] = []
        start: str | None = None
        tail = ""

        def emit(units_: list[str], start_: str | None, tail_: str) -> str:
            first = units_[0] if is_heading(units_[0]) else start_
            chunks.append(Chunk(len(chunks), _render(start_, tail_, units_), segment.location or _section(first)))
            return _render(None, tail_, units_)

        for unit in units:
            if current and len(_render(start, tail, current + [unit])) > max_chars:
                carry: list[str] = []
                while len(current) > 1 and _sticky(current[-1]):
                    carry.insert(0, current.pop())
                carry_start = _last_heading(current, start)
                if carry and len(_render(carry_start, "", carry + [unit])) > max_chars:
                    current.extend(carry)  # they cannot stay together: cut as before
                    carry = []
                text = emit(current, start, tail)
                # carried lines replace the overlap, so nothing is repeated, and
                # a chunk that opens with a heading takes no text from the
                # previous section
                opens_section = is_heading(carry[0] if carry else unit)
                tail = "" if carry or opens_section else (text[-overlap:].split(" ", 1)[-1] if overlap else "")
                current, start = carry, carry_start
            if not current:
                start = heading
            current.append(unit)
            if is_heading(unit):
                heading = unit
        following = segments[index + 1] if index + 1 < len(segments) else None
        if current and following is not None and following.continues:
            # a heading or lead-in at the end of a page belongs to the next
            while current and _sticky(current[-1]):
                pending.insert(0, current.pop())
        if current:
            emit(current, start, tail)
        if len(chunks) > max_chunks:
            raise DocumentTooLarge()
    return chunks


# the knowledge-side state of an approved document (docs/decisions/0022);
# kept apart from approval and deletion
class IndexState(Enum):
    QUEUED = "queued"
    INDEXING = "indexing"
    INDEXED = "indexed"
    # temporary problem (provider unavailable): retried
    FAILED = "failed"
    # permanent problem (unreadable or too large): not retried until reindexed
    NOT_INDEXABLE = "not_indexable"


class IndexProblem(Enum):
    EXTRACTION_FAILED = "extraction_failed"
    NO_TEXT = "no_text"
    TOO_LARGE = "too_large"
    EMBEDDINGS_UNAVAILABLE = "embeddings_unavailable"
    STORAGE_UNAVAILABLE = "storage_unavailable"
