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

CITATION = re.compile(r"\[(\d{1,2})\]")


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
    cited = {int(n) for n in CITATION.findall(text)}
    used = cited & valid
    if not used:
        return refusal()
    # citation markers that point at no source are removed
    cleaned = CITATION.sub(lambda m: m.group(0) if int(m.group(1)) in valid else "", text).strip()
    return Answer(cleaned, grounded=True, sources=tuple(s for s in sources if s.number in used))
