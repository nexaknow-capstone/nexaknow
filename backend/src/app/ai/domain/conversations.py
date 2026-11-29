from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID

# conversation history (specification §9, decisions 47–49, 60, 79, 139;
# docs/decisions/0024)

MAX_TITLE_CHARS = 80
# how much earlier conversation a follow-up question may carry to the model
# (decision 139: strict context limit); older turns are simply left out
HISTORY_MESSAGES = 6
HISTORY_CHAR_BUDGET = 4_000
MAX_LISTED_CONVERSATIONS = 50


class Speaker(Enum):
    USER = "user"
    ASSISTANT = "assistant"


# a document behind an answer, never the document's text (decision 60:
# enough to hide the answer once that document is no longer accessible).
# cited: the answer cites it and it is shown as a source; otherwise the
# model was only given it (docs/decisions/0029). Records written before the
# flag existed hold a grounded answer's cited documents, or the documents
# given to an answer that is not grounded, which is never shown with
# sources; a missing flag means cited
@dataclass(frozen=True)
class SourceRef:
    number: int
    document_id: UUID
    location: str | None
    cited: bool = True


@dataclass(frozen=True)
class Conversation:
    id: UUID
    user_id: str
    title: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Message:
    position: int
    speaker: Speaker
    text: str
    # assistant messages only: whether the answer was grounded, and the
    # documents behind it: every source the model was given, the cited ones
    # marked (docs/decisions/0029); only cited sources of a grounded answer
    # are shown. None marks a general answer
    grounded: bool | None = None
    sources: tuple[SourceRef, ...] = ()
    # documents behind the earlier answers sent to the model with this one,
    # whose text may carry them on (docs/decisions/0030); never numbered,
    # cited or shown
    inherited: frozenset[UUID] = frozenset()

    @property
    def is_general_answer(self) -> bool:
        return self.speaker is Speaker.ASSISTANT and self.grounded is None

    # every document the answer may draw on: its own sources and what it
    # inherited
    @property
    def dependencies(self) -> frozenset[UUID]:
        return frozenset(source.document_id for source in self.sources) | self.inherited

    # an assistant answer stays visible only while every document behind it,
    # cited, only given to the model or inherited, is still one the reader
    # may retrieve; questions are the reader's own text and always stay
    # visible
    def visible_to(self, accessible: set[UUID]) -> bool:
        return self.speaker is Speaker.USER or self.dependencies <= accessible


def title_from(question: str) -> str:
    if len(question) <= MAX_TITLE_CHARS:
        return question
    return question[: MAX_TITLE_CHARS - 1].rstrip() + "…"


# the earlier turns a follow-up question may carry: only visible messages
# (so a revoked document's content never reaches the model again), newest
# last, at most HISTORY_MESSAGES and HISTORY_CHAR_BUDGET characters
def history_for_model(messages: list[Message], accessible: set[UUID]) -> list[Message]:
    return _recent([m for m in messages if m.visible_to(accessible)])


# what an answer inherits from the history sent with it: every dependency of
# each assistant message in it, its own inherited ones included, so they
# pass on from answer to answer (docs/decisions/0030). Questions pass on
# nothing
def inherited_from(history: list[Message]) -> frozenset[UUID]:
    return frozenset(
        document
        for message in history
        if message.speaker is Speaker.ASSISTANT
        for document in message.dependencies
    )


# the newest turns without a gap: once a message does not fit the budget,
# older ones are left out even if they would fit, so a question never loses
# its answer and the latest question is the one that steers the search
def _recent(messages: list[Message]) -> list[Message]:
    chosen: list[Message] = []
    used = 0
    for message in reversed(messages[-HISTORY_MESSAGES:]):
        if used + len(message.text) > HISTORY_CHAR_BUDGET:
            break
        chosen.append(message)
        used += len(message.text)
    return list(reversed(chosen))
