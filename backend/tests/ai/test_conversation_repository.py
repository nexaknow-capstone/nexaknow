from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.adapters.outbound.persistence.conversation_repository import SqlAlchemyConversationRepository
from app.ai.adapters.outbound.persistence.models import ChatMessageRecord
from app.ai.domain.conversations import Conversation, Message, SourceRef, Speaker

# how an answer's documents are stored in chat_messages.sources (JSONB,
# docs/decisions/0029), on nexaknow_test. The client fixture (tests/
# conftest.py) seeds the users and removes every conversation afterwards

NOW = datetime(2026, 11, 29, 9, 0, tzinfo=UTC)
CITED, GIVEN = uuid4(), uuid4()


@pytest.fixture
def conversation(client, migrated_engine):
    started = Conversation(uuid4(), "user_employee", "Travel budget", NOW, NOW)
    with Session(migrated_engine) as session:
        SqlAlchemyConversationRepository(session).add(started)
        session.commit()
    return started


def test_cited_and_uncited_sources_survive_a_round_trip(migrated_engine, conversation):
    sources = (SourceRef(1, CITED, "page 1", cited=True), SourceRef(2, GIVEN, None, cited=False))
    with Session(migrated_engine) as session:
        SqlAlchemyConversationRepository(session).append(
            conversation.id, Message(0, Speaker.ASSISTANT, "It is 5000 euros [1].", True, sources), NOW
        )
        session.commit()

    with Session(migrated_engine) as session:
        stored = session.scalar(select(ChatMessageRecord.sources))
        [message] = SqlAlchemyConversationRepository(session).messages(conversation.id)

    assert stored == [
        {"number": 1, "document_id": str(CITED), "location": "page 1", "cited": True},
        {"number": 2, "document_id": str(GIVEN), "location": None, "cited": False},
    ]
    assert message.sources == sources


# an entry written before the flag existed was a cited document
def test_a_legacy_source_without_cited_is_read_as_cited(migrated_engine, conversation):
    with Session(migrated_engine) as session:
        session.add(ChatMessageRecord(
            session_id=conversation.id, position=0, speaker="assistant", content="It is 5000 euros [1].",
            grounded=True, sources=[{"number": 1, "document_id": str(CITED), "location": "page 1"}],
            created_at=NOW,
        ))
        session.commit()

    with Session(migrated_engine) as session:
        [message] = SqlAlchemyConversationRepository(session).messages(conversation.id)

    assert message.sources == (SourceRef(1, CITED, "page 1", cited=True),)
    assert message.inherited == frozenset()


# inherited documents (docs/decisions/0030) follow the numbered entries,
# sorted, with no number, location or cited flag
def test_inherited_documents_survive_a_round_trip(migrated_engine, conversation):
    first, second = sorted((uuid4(), uuid4()), key=str)
    sources = (SourceRef(1, CITED, "page 1", cited=True), SourceRef(2, GIVEN, None, cited=False))
    written = Message(3, Speaker.ASSISTANT, "It is 5000 euros [1].", True, sources, frozenset({second, first}))
    with Session(migrated_engine) as session:
        SqlAlchemyConversationRepository(session).append(conversation.id, written, NOW)
        session.commit()

    with Session(migrated_engine) as session:
        stored = session.scalar(select(ChatMessageRecord.sources))
        [message] = SqlAlchemyConversationRepository(session).messages(conversation.id)

    assert stored == [
        {"number": 1, "document_id": str(CITED), "location": "page 1", "cited": True},
        {"number": 2, "document_id": str(GIVEN), "location": None, "cited": False},
        {"kind": "inherited", "document_id": str(first)},
        {"kind": "inherited", "document_id": str(second)},
    ]
    assert message == written


# a kind this code does not know is still a document behind the answer:
# checked for access, never read as a numbered source
def test_an_entry_of_unknown_kind_is_a_dependency_never_a_source(migrated_engine, conversation):
    unknown = uuid4()
    with Session(migrated_engine) as session:
        session.add(ChatMessageRecord(
            session_id=conversation.id, position=0, speaker="assistant", content="It is 5000 euros [1].",
            grounded=True, created_at=NOW, sources=[
                {"number": 1, "document_id": str(CITED), "location": None, "cited": True},
                {"kind": "something-new", "document_id": str(unknown), "number": 2, "cited": True},
            ],
        ))
        session.commit()

    with Session(migrated_engine) as session:
        [message] = SqlAlchemyConversationRepository(session).messages(conversation.id)

    assert message.sources == (SourceRef(1, CITED, None, cited=True),)
    assert message.inherited == {unknown}
    assert not message.visible_to({CITED})
