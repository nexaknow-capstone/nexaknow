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
from app.ai.application.general_answer import GENERAL_SYSTEM_PROMPT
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

# conversation history (docs/decisions/0024) and message routing (0026) on
# the real app and nexaknow_test (fixtures client and sign_in_as from
# tests/conftest.py). The chat model is a test double that repeats the
# document's secret marker in its document answers, so the tests can prove
# whether an earlier answer's content reaches the model again; it answers
# general messages with a greeting carrying a stray citation marker

ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
FINANCE = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "finance")
HR = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "hr")
START = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


GREETING = "¡Hola! Soy NexaKnow. ¿En qué puedo ayudarte?"


class EchoingModel:
    def __init__(self):
        self.prompts = []
        self.systems = []
        self.fail = False
        # one embedder for every request, so tests can count its calls
        self.embeddings = FakeEmbeddings()

    def complete(self, system, user, max_tokens):
        if self.fail:
            raise ChatUnavailable()
        self.prompts.append(user)
        self.systems.append(system)
        if system == GENERAL_SYSTEM_PROMPT:
            return GREETING + " [2]"
        return "The travel budget is FINANCE-SECRET 5000 euros [1]."


@pytest.fixture
def model(client):
    echoing = EchoingModel()
    app.dependency_overrides[get_chat_model_builder] = lambda: lambda: echoing
    app.dependency_overrides[get_embeddings_builder] = lambda: lambda: echoing.embeddings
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
        "grounded": None, "sources": [], "mode": None,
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
        "mode": "documents",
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


def test_conversation_endpoints_need_a_signed_in_provisioned_user(client, sign_in_as, monkeypatch):
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "http://localhost:5173")
    assert client.get("/ai/conversations").status_code == 401
    sign_in_as("user_not_provisioned")
    assert client.get("/ai/conversations").status_code == 403


# message routing (docs/decisions/0026)


@pytest.mark.parametrize("message", ["Hola", "Explain what RAG is", "Help me understand how to use NexaKnow"])
def test_general_messages_get_a_natural_reply_without_embeddings_or_retrieval(
    client, sign_in_as, model, corpus, migrated_engine, message
):
    sign_in_as("user_employee")

    response = ask(client, message)

    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "general"
    assert body["answer"] == GREETING  # the stray [2] is removed
    assert (body["grounded"], body["sources"]) == (False, [])
    assert model.embeddings.calls == 0  # nothing embedded, nothing retrieved
    assert model.systems == [GENERAL_SYSTEM_PROMPT]
    # no document text can reach a general prompt
    assert "SECRET" not in model.prompts[0]
    assert ("user_employee", "ai.ask", "success") in events(migrated_engine)


def test_a_greeting_with_an_enterprise_question_takes_the_document_path(
    client, sign_in_as, model, corpus
):
    sign_in_as("user_employee")

    body = ask(client, "Hola, ¿cuál es nuestro presupuesto?").json()

    assert body["mode"] == "documents"
    # embedded as a search question and looked up in the documents
    assert model.embeddings.queries == ["Hola, ¿cuál es nuestro presupuesto?"]
    assert GENERAL_SYSTEM_PROMPT not in model.systems
    # the English test documents do not answer it: refused, never answered generally
    assert (body["grounded"], body["sources"]) == (False, [])
    assert body["answer"].startswith("I could not find enough information")


def test_an_enterprise_question_without_evidence_is_still_refused(client, sign_in_as, model, corpus):
    sign_in_as("user_employee")

    body = ask(client, "What is our parental leave policy in Peru?").json()

    assert body["mode"] == "documents"
    assert (body["grounded"], body["sources"]) == (False, [])
    assert body["answer"].startswith("I could not find enough information")
    assert model.prompts == []  # no evidence: the model is never called


def test_a_general_reply_never_carries_earlier_document_answers(client, sign_in_as, model, corpus):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]  # a document answer with FINANCE-SECRET

    body = ask(client, "Gracias", conversation_id).json()

    assert body["mode"] == "general"
    general_prompt = model.prompts[-1]
    assert "User: What is the travel budget?" in general_prompt  # the user's own words
    assert "FINANCE-SECRET" not in general_prompt  # never the document answer


def test_another_departments_documents_never_reach_either_path(client, sign_in_as, model, corpus):
    sign_in_as("user_other")  # hr: may see only hr.txt
    conversation_id = ask(client, "Hola").json()["conversation_id"]

    documents = ask(client, "What is the travel budget?", conversation_id).json()

    assert [s["filename"] for s in documents["sources"]] == ["hr.txt"]
    assert all("FINANCE-SECRET" not in prompt for prompt in model.prompts)


def test_a_reopened_conversation_marks_general_answers(client, sign_in_as, model, corpus, migrated_engine):
    sign_in_as("user_employee")
    conversation_id = ask(client, "Hola").json()["conversation_id"]
    ask(client, "What is the travel budget?", conversation_id)
    move_to(migrated_engine, "user_employee", "hr")  # the finance answer becomes hidden

    messages = client.get(f"/ai/conversations/{conversation_id}").json()["messages"]

    assert [(m["speaker"], m["mode"], m["hidden"]) for m in messages] == [
        ("user", None, False),
        ("assistant", "general", False),  # no document behind it, so never hidden
        ("user", None, False),
        ("assistant", "documents", True),
    ]
    assert (messages[1]["text"], messages[1]["grounded"], messages[1]["sources"]) == (GREETING, False, [])


def test_general_messages_are_rate_limited_too(client, sign_in_as, model, corpus):
    app.dependency_overrides[get_question_limiter] = lambda: LIMIT_ONE
    sign_in_as("user_employee")

    assert ask(client, "Hola").status_code == 200
    assert ask(client, "Hola").status_code == 429


def test_nothing_is_stored_when_the_general_path_is_unavailable(client, sign_in_as, model, corpus, migrated_engine):
    sign_in_as("user_employee")
    model.fail = True

    response = ask(client, "Hola")

    assert response.status_code == 503
    with Session(migrated_engine) as session:
        assert session.scalars(select(ChatSessionRecord)).all() == []
    assert ("user_employee", "ai.ask", "failed") in events(migrated_engine)


LIMIT_ONE = SlidingWindowLimiter(1, 3600)


MIXED = "Explain travel budgets generally, and what is our travel budget?"


# a message that also asks about the organization takes only the document
# path (docs/decisions/0026): one answer, checked and cited, and the general
# part is never answered from general knowledge
def test_a_mixed_message_takes_only_the_document_path(client, sign_in_as, model, corpus, migrated_engine):
    sign_in_as("user_employee")

    response = ask(client, MIXED)

    body = response.json()
    assert body["mode"] == "documents"
    assert "general_answer" not in body
    assert body["grounded"] is True
    assert [s["filename"] for s in body["sources"]] == ["finance.txt"]
    # one call, on the document path, with the whole message
    assert GENERAL_SYSTEM_PROMPT not in model.systems
    [documents_prompt] = model.prompts
    assert f"Question: {MIXED}" in documents_prompt
    assert model.embeddings.queries == [MIXED]
    # stored as one question and one answer
    assert stored_messages(migrated_engine) == [(0, "user"), (1, "assistant")]


def test_a_mixed_message_without_evidence_is_refused_without_a_general_answer(
    client, sign_in_as, model, corpus
):
    sign_in_as("user_employee")

    body = ask(client, "Explain parental leave generally, and tell me our policy for Peru").json()

    assert (body["mode"], body["grounded"], body["sources"]) == ("documents", False, [])
    assert body["answer"].startswith("I could not find enough information")
    assert model.prompts == []  # no evidence: no model call at all, so nothing general either


def test_general_questions_work_without_any_indexed_document(client, sign_in_as, model):
    sign_in_as("user_employee")  # no corpus: nothing approved, nothing indexed

    body = ask(client, "Give me information about operational processes").json()

    assert (body["mode"], body["answer"]) == ("general", GREETING)
    assert model.embeddings.calls == 0


def test_an_organization_question_without_any_indexed_document_is_refused(client, sign_in_as, model):
    sign_in_as("user_employee")

    body = ask(client, "What is our inventory procedure?").json()

    assert (body["mode"], body["grounded"], body["sources"]) == ("documents", False, [])
    assert model.prompts == []  # no evidence, no model call, nothing invented


@pytest.mark.parametrize("follow_up", ["And in dollars?", "What about hotels?", "Gracias, ¿y para los gerentes?"])
def test_an_ambiguous_follow_up_keeps_the_document_context(client, sign_in_as, model, corpus, follow_up):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]  # a document answer

    body = ask(client, follow_up, conversation_id).json()

    assert body["mode"] == "documents"
    assert GENERAL_SYSTEM_PROMPT not in model.systems
    # the earlier question travels with it, so the follow-up is understood
    assert model.embeddings.queries[-1] == f"What is the travel budget?\n{follow_up}"


def test_a_new_general_request_after_a_document_answer_is_general(client, sign_in_as, model, corpus):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]  # a document answer

    body = ask(client, "Hola, ¿qué es RAG?", conversation_id).json()

    assert (body["mode"], body["answer"]) == ("general", GREETING)
    assert model.systems[-1] == GENERAL_SYSTEM_PROMPT
