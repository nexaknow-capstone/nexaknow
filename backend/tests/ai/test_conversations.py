from uuid import uuid4

from app.ai.domain.conversations import (
    HISTORY_CHAR_BUDGET,
    HISTORY_MESSAGES,
    MAX_TITLE_CHARS,
    Message,
    SourceRef,
    Speaker,
    history_for_model,
    title_from,
)

# the pure rules of conversation history (docs/decisions/0024)

DOC = uuid4()


def question(position, text="q"):
    return Message(position, Speaker.USER, text)


def answer(position, text="a", document=DOC):
    return Message(position, Speaker.ASSISTANT, text, grounded=True, sources=(SourceRef(1, document, None),))


def test_a_short_question_is_its_own_title():
    assert title_from("What is the travel budget?") == "What is the travel budget?"


def test_a_long_question_is_shortened_to_the_title_limit():
    title = title_from("word " * 100)

    assert len(title) == MAX_TITLE_CHARS
    assert title.endswith("…")


def test_an_answer_is_visible_only_while_every_cited_document_is_accessible():
    other = uuid4()
    both = Message(1, Speaker.ASSISTANT, "a", True, (SourceRef(1, DOC, None), SourceRef(2, other, None)))

    assert both.visible_to({DOC, other})
    assert not both.visible_to({DOC})
    # a refusal cites nothing and a question is the reader's own text
    assert Message(1, Speaker.ASSISTANT, "no", False).visible_to(set())
    assert question(0).visible_to(set())


def test_history_keeps_only_the_most_recent_messages():
    messages = [question(i) if i % 2 == 0 else answer(i) for i in range(20)]

    kept = history_for_model(messages, {DOC})

    assert [m.position for m in kept] == list(range(20 - HISTORY_MESSAGES, 20))


def test_history_stays_within_the_character_budget_dropping_the_oldest():
    long = "x" * (HISTORY_CHAR_BUDGET // 2)
    messages = [question(0, long), answer(1, long), question(2, "short")]

    kept = history_for_model(messages, {DOC})

    assert [m.position for m in kept] == [1, 2]


def test_history_leaves_out_answers_the_reader_can_no_longer_see():
    messages = [question(0), answer(1, document=uuid4()), question(2), answer(3)]

    assert [m.position for m in history_for_model(messages, {DOC})] == [0, 2, 3]
