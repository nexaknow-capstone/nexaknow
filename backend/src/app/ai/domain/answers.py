import re
from dataclasses import dataclass
from uuid import UUID

from app.ai.domain.intent import Route

# the Copilot's grounding rules (specification §7–8, docs/decisions/0022)

MAX_QUESTION_CHARS = 2000
# context sent to the model: kept small for cost and latency (decision 79)
CONTEXT_CHAR_BUDGET = 12_000
MAX_SOURCES = 6
# a chunk counts as evidence if it matches the question's words or is at
# least this similar to it; below that the Copilot does not answer
MIN_SIMILARITY = 0.30
EXCERPT_CHARS = 300
# the model says this, alone, when the sources do not answer the question
NO_ANSWER = "NO_ANSWER"

INSUFFICIENT_EVIDENCE = (
    "I could not find enough information about this in the documents you can access, "
    "so I will not guess. Try rephrasing the question or ask a document owner."
)

# a citation marker: one source number, or several in one bracket, as
# models write them ("[1]", "[1, 2, 3]"); "[1][2]" is two markers
CITATION = re.compile(r"\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]")


def _cited_numbers(marker_group: str) -> list[int]:
    return [int(number) for number in marker_group.split(",")]


class InvalidQuestion(ValueError):
    pass


def check_question(raw: str) -> str:
    question = " ".join(raw.split())
    if not question:
        raise InvalidQuestion("Enter a question")
    if len(question) > MAX_QUESTION_CHARS:
        raise InvalidQuestion("The question is too long")
    return question


@dataclass(frozen=True)
class Source:
    number: int
    document_id: UUID
    filename: str
    location: str | None
    excerpt: str


@dataclass(frozen=True)
class Answer:
    text: str
    # True only when the text is an answer supported by cited sources
    grounded: bool
    sources: tuple[Source, ...]
    # GENERAL: a conversational answer from the chat model, never grounded
    # and never with sources (docs/decisions/0026)
    route: Route = Route.DOCUMENTS


def refusal() -> Answer:
    return Answer(INSUFFICIENT_EVIDENCE, grounded=False, sources=())


# keeps an answer only if it cites at least one of the given sources, and
# keeps only the sources it cites; anything else becomes a refusal, so an
# uncited or invented answer is never shown as grounded
def ground(model_text: str, sources: list[Source]) -> Answer:
    text = model_text.strip()
    if not text or text == NO_ANSWER or text.startswith(NO_ANSWER):
        return refusal()
    valid = {s.number for s in sources}
    cited = {n for group in CITATION.findall(text) for n in _cited_numbers(group)}
    used = cited & valid
    if not used:
        return refusal()

    # numbers that point at no source are removed from their marker, and a
    # marker left with none is removed ("[1, 9]" → "[1]", "[8, 9]" → "")
    def keep_valid(marker: re.Match[str]) -> str:
        numbers = _cited_numbers(marker.group(1))
        kept = [n for n in numbers if n in valid]
        if kept == numbers:
            return marker.group(0)
        return f"[{', '.join(str(n) for n in kept)}]" if kept else ""

    cleaned = CITATION.sub(keep_valid, text).strip()
    return Answer(cleaned, grounded=True, sources=tuple(s for s in sources if s.number in used))
