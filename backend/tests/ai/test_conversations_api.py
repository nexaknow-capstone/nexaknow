from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.ai.adapters.inbound.api import (
    get_chat_model_builder,
    get_configured,
    get_embeddings_builder,
    get_question_limiter,
)
from app.ai.adapters.outbound.persistence.models import ChatMessageRecord, ChatSessionRecord
from app.ai.application.ports import ChatUnavailable
from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
)
from app.documents.adapters.outbound.storage.local_storage import LocalDocumentStorage
from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
)
from app.documents.domain.deletion import DeletionSource
from app.documents.domain.documents import StoredFile, submit_document
from app.identity.adapters.outbound.persistence.models import UserRecord
from app.knowledge.infrastructure.indexing_runner import index_pending
from app.main import app
from app.shared.infrastructure.database import create_session_factory
from app.shared.infrastructure.rate_limit import SlidingWindowLimiter
from knowledge_support import FakeEmbeddings

# conversation history (docs/decisions/0024) on the real app and nexaknow_test
# (fixtures client and sign_in_as from tests/conftest.py). The chat model is a
# test double that repeats the document's secret marker in its answer, so the
# tests can prove whether an earlier answer's content reaches the model again

ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
FINANCE = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "finance")
HR = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "hr")
START = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


class EchoingModel:
    def __init__(self):
        self.prompts = []
        self.fail = False

    def complete(self, system, user, max_tokens):
        if self.fail:
            raise ChatUnavailable()
        self.prompts.append(user)
        return "The travel budget is FINANCE-SECRET 5000 euros [1]."


@pytest.fixture
def model(client):
    echoing = EchoingModel()
    app.dependency_overrides[get_chat_model_builder] = lambda: lambda: echoing
    app.dependency_overrides[get_embeddings_builder] = lambda: FakeEmbeddings
    app.dependency_overrides[get_configured] = lambda: lambda: True
    app.dependency_overrides[get_question_limiter] = lambda: SlidingWindowLimiter(100, 3600)
    return echoing


@pytest.fixture
def corpus(client, migrated_engine, tmp_path):
    storage = LocalDocumentStorage(tmp_path / "documents")
    factory = create_session_factory(migrated_engine)
    docs = {}
    for minute, (name, text, rules) in enumerate([
        ("finance", "FINANCE-SECRET travel budget is 5000 euros", (FINANCE,)),
        ("hr", "HR-SECRET travel budget is 3000 euros", (HR,)),
    ]):
        body = text.encode()
        file = StoredFile(f"{name}.txt", "text/plain", len(body), "a" * 64, storage.put(body))
        docs[name] = submit_document(ADMIN, uuid4(), file, "finance", rules, START + timedelta(minutes=minute))
        with factory() as session:
            SqlAlchemyDocumentRepository(session).save(docs[name])
            session.commit()
    index_pending(factory, storage, FakeEmbeddings())
    return docs


def ask(client, question="What is the travel budget?", conversation_id=None):
    body = {"question": question}
    if conversation_id is not None:
        body["conversation_id"] = conversation_id
    return client.post("/ai/ask", json=body)


def stored_messages(engine) -> list[tuple]:
    with Session(engine) as session:
        return [
            (m.position, m.speaker)
            for m in session.scalars(select(ChatMessageRecord).order_by(ChatMessageRecord.position))
        ]


def events(engine) -> list[tuple]:
    with Session(engine) as session:
        return [
            (e.actor_id, e.action, e.outcome)
            for e in session.scalars(select(AuditEventRecord).order_by(AuditEventRecord.occurred_at))
        ]


def move_to(engine, user_id, department):
    with Session(engine) as session:
        session.execute(update(UserRecord).where(UserRecord.id == user_id).values(department=department))
        session.commit()


def test_a_first_question_starts_a_conversation_that_can_be_reopened(
    client, sign_in_as, model, corpus
):
    sign_in_as("user_employee")

    answer = ask(client).json()
    conversation_id = answer["conversation_id"]

    listed = client.get("/ai/conversations")
    assert listed.status_code == 200
    assert listed.headers["Cache-Control"] == "no-store"
    assert [(c["id"], c["title"]) for c in listed.json()] == [
        (conversation_id, "What is the travel budget?")
    ]
    opened = client.get(f"/ai/conversations/{conversation_id}")
    assert opened.status_code == 200
    question, reply = opened.json()["messages"]
    assert question == {
        "speaker": "user", "text": "What is the travel budget?", "hidden": False,
        "grounded": None, "sources": [],
    }
    assert reply["speaker"] == "assistant"
    assert reply["text"] == answer["answer"]
    assert reply["grounded"] is True
    # sources are reconstructed from document ids: no excerpt text is stored
    assert reply["sources"] == [{
        "number": 1, "document_id": str(corpus["finance"].id),
        "filename": "finance.txt", "location": None,
    }]


def test_a_follow_up_carries_the_earlier_turns_without_old_citations(
    client, sign_in_as, model, corpus, migrated_engine
):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]

    response = ask(client, "And in dollars?", conversation_id)

    assert response.status_code == 200
    assert response.json()["conversation_id"] == conversation_id
    assert stored_messages(migrated_engine) == [
        (0, "user"), (1, "assistant"), (2, "user"), (3, "assistant"),
    ]
    follow_up = model.prompts[-1]
    conversation = follow_up.split("<conversation>")[1].split("</conversation>")[0]
    assert "User: What is the travel budget?" in conversation
    assert "Assistant: The travel budget is FINANCE-SECRET 5000 euros ." in conversation
    # the earlier answer's [1] is removed, so it cannot be mistaken for a source
    assert "[1]" not in conversation


# decision 60: once the reader may no longer see a cited document, the
# answer is hidden and its content never reaches the model again
def test_an_answer_citing_a_revoked_document_is_hidden_and_not_sent_again(
    client, sign_in_as, model, corpus, migrated_engine
):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]
    move_to(migrated_engine, "user_employee", "hr")

    opened = client.get(f"/ai/conversations/{conversation_id}").json()
    question, reply = opened["messages"]
    assert question["text"] == "What is the travel budget?"  # their own words stay
    assert reply == {
        "speaker": "assistant", "text": None, "hidden": True, "grounded": None, "sources": [],
    }
    assert "FINANCE-SECRET" not in str(opened)

    ask(client, "And in dollars?", conversation_id)
    assert "FINANCE-SECRET" not in model.prompts[-1]


def test_an_answer_citing_a_deleted_document_is_hidden(
    client, sign_in_as, model, corpus, migrated_engine
):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]
    with Session(migrated_engine) as session:
        repository = SqlAlchemyDocumentRepository(session)
        repository.save(repository.get(corpus["finance"].id).soft_delete(
            ADMIN, datetime.now(UTC), timedelta(days=30), DeletionSource.DIRECT, "old"))
        session.commit()

    reply = client.get(f"/ai/conversations/{conversation_id}").json()["messages"][1]

    assert reply["hidden"] is True
    assert reply["text"] is None


@pytest.mark.parametrize("intruder", ["user_manager", "user_admin", "user_other"])
def test_nobody_else_can_read_continue_or_delete_a_conversation(
    client, sign_in_as, model, corpus, migrated_engine, intruder
):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]
    prompts_before = len(model.prompts)

    sign_in_as(intruder)
    assert client.get("/ai/conversations").json() == []
    for response in (
        client.get(f"/ai/conversations/{conversation_id}"),
        ask(client, "Tell me more", conversation_id),
        client.delete(f"/ai/conversations/{conversation_id}"),
    ):
        assert response.status_code == 404
        assert response.json() == {"detail": "Conversation not found"}

    # nothing was added, the model was not called, and the attempts are audited
    assert stored_messages(migrated_engine) == [(0, "user"), (1, "assistant")]
    assert len(model.prompts) == prompts_before
    denials = [e for e in events(migrated_engine) if e[0] == intruder and e[2] == "denied"]
    assert [a for _, a, _ in denials] == [
        "ai.conversation_read", "ai.conversation_read", "ai.conversation_delete",
    ]


def test_deleting_a_conversation_removes_its_messages_and_is_audited(
    client, sign_in_as, model, corpus, migrated_engine
):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]

    response = client.delete(f"/ai/conversations/{conversation_id}")

    assert response.status_code == 204
    assert client.get("/ai/conversations").json() == []
    assert client.get(f"/ai/conversations/{conversation_id}").status_code == 404
    assert stored_messages(migrated_engine) == []
    assert ("user_employee", "ai.conversation_delete", "success") in events(migrated_engine)


def test_a_refusal_is_kept_in_the_conversation_without_sources(
    client, sign_in_as, model, corpus
):
    sign_in_as("user_employee")

    answer = ask(client, "What is the parental leave policy in Peru?").json()

    reply = client.get(f"/ai/conversations/{answer['conversation_id']}").json()["messages"][1]
    assert reply["grounded"] is False
    assert reply["sources"] == []
    assert reply["text"] == answer["answer"]


def test_nothing_is_stored_when_the_copilot_is_unavailable(
    client, sign_in_as, model, corpus, migrated_engine
):
    sign_in_as("user_employee")
    model.fail = True

    response = ask(client)

    assert response.status_code == 503
    assert client.get("/ai/conversations").json() == []
    with Session(migrated_engine) as session:
        assert session.scalars(select(ChatSessionRecord)).all() == []


def test_an_unknown_conversation_is_not_found(client, sign_in_as, model, corpus):
    sign_in_as("user_employee")

    assert ask(client, "Hello?", str(uuid4())).status_code == 404
    assert client.get(f"/ai/conversations/{uuid4()}").status_code == 404
    assert client.delete(f"/ai/conversations/{uuid4()}").status_code == 404


def test_conversation_endpoints_need_a_signed_in_provisioned_user(client, sign_in_as):
    assert client.get("/ai/conversations").status_code == 401
    sign_in_as("user_not_provisioned")
    assert client.get("/ai/conversations").status_code == 403
