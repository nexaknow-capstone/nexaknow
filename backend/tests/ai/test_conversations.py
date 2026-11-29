from uuid import uuid4

from app.ai.domain.conversations import (
    HISTORY_CHAR_BUDGET,
    HISTORY_MESSAGES,
    MAX_TITLE_CHARS,
    Message,
    SourceRef,
    Speaker,
    history_for_model,
    inherited_from,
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


# records written before the cited flag hold cited documents only
def test_a_source_reference_without_a_cited_flag_counts_as_cited():
    assert SourceRef(1, DOC, None).cited is True


# a document only given to the model counts like a cited one: revoking
# either hides the answer (docs/decisions/0029)
def test_an_answer_is_hidden_when_any_stored_document_is_revoked_cited_or_not():
    given = uuid4()
    reply = Message(
        1, Speaker.ASSISTANT, "a [1]", True,
        (SourceRef(1, DOC, None, cited=True), SourceRef(2, given, None, cited=False)),
    )

    assert reply.visible_to({DOC, given, uuid4()})
    assert not reply.visible_to({given})  # the cited document is revoked
    assert not reply.visible_to({DOC})  # the uncited one is revoked


def test_history_keeps_only_the_most_recent_messages():
    messages = [question(i) if i % 2 == 0 else answer(i) for i in range(20)]

    kept = history_for_model(messages, {DOC})

    assert [m.position for m in kept] == list(range(20 - HISTORY_MESSAGES, 20))


def test_history_stays_within_the_character_budget_dropping_the_oldest():
    long = "x" * (HISTORY_CHAR_BUDGET // 2)
    messages = [question(0, long), answer(1, long), question(2, "short")]

    kept = history_for_model(messages, {DOC})

    assert [m.position for m in kept] == [1, 2]


# a message over the remaining budget ends the history: older, smaller
# messages are not added after the gap, so no answer is shown without its
# question and no older question steers the search
def test_history_is_the_newest_turns_without_a_gap():
    messages = [
        question(0, "short older question"), answer(1, "short older answer"),
        question(2, "x" * (HISTORY_CHAR_BUDGET - 100)), answer(3, "y" * 200),
    ]

    kept = history_for_model(messages, {DOC})

    assert [m.position for m in kept] == [3]


def test_history_leaves_out_answers_the_reader_can_no_longer_see():
    messages = [question(0), answer(1, document=uuid4()), question(2), answer(3)]

    assert [m.position for m in history_for_model(messages, {DOC})] == [0, 2, 3]


# inherited documents: those behind the earlier answers sent to the model
# with an answer (docs/decisions/0030)

EARLIER = uuid4()


def test_an_answers_dependencies_are_its_sources_and_its_inherited_documents():
    given = uuid4()
    reply = Message(
        3, Speaker.ASSISTANT, "a [1]", True,
        (SourceRef(1, DOC, None), SourceRef(2, given, None, cited=False)), inherited=frozenset({EARLIER}),
    )

    assert reply.dependencies == {DOC, given, EARLIER}
    assert Message(1, Speaker.ASSISTANT, "a").dependencies == frozenset()


def test_an_answer_is_hidden_when_an_inherited_document_is_revoked():
    reply = Message(3, Speaker.ASSISTANT, "a [1]", True, (SourceRef(1, DOC, None),), inherited=frozenset({EARLIER}))

    assert reply.visible_to({DOC, EARLIER, uuid4()})
    assert not reply.visible_to({DOC})
    # an answer with no sources of its own still depends on what it inherited
    general = Message(3, Speaker.ASSISTANT, "hi", None, inherited=frozenset({EARLIER}))
    assert not general.visible_to(set())


def test_only_assistant_messages_in_the_history_pass_on_documents():
    history = [question(0), answer(1, document=EARLIER), question(2), answer(3)]

    assert inherited_from(history) == {EARLIER, DOC}
    assert inherited_from([question(0), question(2)]) == frozenset()
    assert inherited_from([]) == frozenset()


def test_inherited_documents_include_what_earlier_answers_inherited():
    first = uuid4()
    second = Message(3, Speaker.ASSISTANT, "b [1]", True, (SourceRef(1, DOC, None),), inherited=frozenset({first}))

    # the first answer is no longer in the history, but the second carries it
    assert inherited_from([question(2), second]) == {DOC, first}


def test_an_answer_hidden_by_an_inherited_document_never_enters_the_history():
    carried = Message(3, Speaker.ASSISTANT, "b [1]", True, (SourceRef(1, DOC, None),), inherited=frozenset({EARLIER}))
    messages = [question(0), answer(1, document=EARLIER), question(2), carried, question(4)]

    kept = history_for_model(messages, {DOC})  # EARLIER is revoked

    assert [m.position for m in kept] == [0, 2, 4]
    assert inherited_from(kept) == frozenset()
