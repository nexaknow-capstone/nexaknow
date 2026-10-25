from dataclasses import dataclass
from enum import Enum

# chunking strategy (docs/decisions/0022): deterministic and testable.
# Text is split on paragraph boundaries into chunks of at most
# MAX_CHUNK_CHARS; a paragraph longer than that is cut on whitespace. Each
# chunk repeats up to OVERLAP_CHARS from the end of the previous chunk of the
# same segment, so a sentence cut at a boundary is still found whole. Every
# chunk keeps its location (page, sheet, slide or section) for citations
MAX_CHUNK_CHARS = 1200
OVERLAP_CHARS = 150
# cost control (specification §18): documents beyond this are not indexed
MAX_CHUNKS_PER_DOCUMENT = 400


# a piece of extracted text and where it came from, such as "page 3"
@dataclass(frozen=True)
class Segment:
    text: str
    location: str | None = None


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


def chunk_segments(
    segments: list[Segment],
    max_chars: int = MAX_CHUNK_CHARS,
    overlap: int = OVERLAP_CHARS,
    max_chunks: int = MAX_CHUNKS_PER_DOCUMENT,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for segment in segments:
        paragraphs = [p.strip() for p in segment.text.replace("\r\n", "\n").split("\n\n")]
        units: list[str] = []
        for paragraph in paragraphs:
            normalized = " ".join(paragraph.split())
            if not normalized:
                continue
            # room for the overlap tail and its separating space
            units.extend(_split_long(normalized, max_chars - overlap - 1))
        current, previous_tail = "", ""
        for unit in units:
            candidate = f"{current}\n\n{unit}" if current else unit
            if len(candidate) <= max_chars:
                current = candidate
                continue
            chunks.append(Chunk(len(chunks), current, segment.location))
            previous_tail = current[-overlap:].split(" ", 1)[-1] if overlap else ""
            current = f"{previous_tail} {unit}".strip() if previous_tail else unit
        if current:
            chunks.append(Chunk(len(chunks), current, segment.location))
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
