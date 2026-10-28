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


# which document an answer cited, never the document's text (decision 60:
# enough to hide the answer once that document is no longer accessible)
@dataclass(frozen=True)
class SourceRef:
    number: int
    document_id: UUID
    location: str | None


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
    # assistant messages only: whether the answer was grounded, and its
    # sources. None on an assistant message marks a general answer
    # (docs/decisions/0026): from the chat model, without documents
    grounded: bool | None = None
    sources: tuple[SourceRef, ...] = ()

    @property
    def is_general_answer(self) -> bool:
        return self.speaker is Speaker.ASSISTANT and self.grounded is None

    # an assistant answer stays visible only while every document it cited
    # is still one the reader may retrieve; questions are the reader's own
    # text and always stay visible
    def visible_to(self, accessible: set[UUID]) -> bool:
        return self.speaker is Speaker.USER or all(
            source.document_id in accessible for source in self.sources
        )


def title_from(question: str) -> str:
    if len(question) <= MAX_TITLE_CHARS:
        return question
    return question[: MAX_TITLE_CHARS - 1].rstrip() + "…"


# the earlier turns a follow-up question may carry: only visible messages
# (so a revoked document's content never reaches the model again), newest
# last, at most HISTORY_MESSAGES and HISTORY_CHAR_BUDGET characters
def history_for_model(messages: list[Message], accessible: set[UUID]) -> list[Message]:
    return _recent([m for m in messages if m.visible_to(accessible)])


# the earlier turns a general answer may carry (docs/decisions/0026): the
# user's own messages and earlier general answers only. Answers from the
# document path are left out, so no document content reaches a reply that
# is not checked against sources
def general_history(messages: list[Message]) -> list[Message]:
    return _recent([m for m in messages if m.speaker is Speaker.USER or m.is_general_answer])


def _recent(messages: list[Message]) -> list[Message]:
    chosen: list[Message] = []
    used = 0
    for message in reversed(messages[-HISTORY_MESSAGES:]):
        if used + len(message.text) > HISTORY_CHAR_BUDGET:
            break
        chosen.append(message)
        used += len(message.text)
    return list(reversed(chosen))
