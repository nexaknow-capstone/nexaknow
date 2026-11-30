import re
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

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
from app.ai.application.ask_question import SYSTEM_PROMPT
from app.ai.application.ports import ChatUnavailable
from app.ai.domain.conversations import HISTORY_CHAR_BUDGET
from app.audit.adapters.outbound.persistence.audit_log import SqlAlchemyAuditLog
from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.documents.adapters.outbound.ledger.local_ledger import LocalPurgeLedger
from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
)
from app.documents.adapters.outbound.storage.local_storage import LocalDocumentStorage
from app.documents.application.manage_deletion import request_early_purge
from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
)
from app.documents.domain.deletion import DeletionSource
from app.documents.domain.documents import StoredFile, submit_document
from app.documents.infrastructure.purge_runner import PurgeOutcome, run_purge
from app.identity.adapters.outbound.persistence.models import UserRecord
from app.knowledge.infrastructure.indexing_runner import index_pending
from app.main import app
from app.shared.infrastructure.database import create_session_factory
from app.shared.infrastructure.rate_limit import SlidingWindowLimiter
from knowledge_support import FakeEmbeddings

# conversation history (docs/decisions/0024) and the single answering path
# (0028) on the real app and nexaknow_test (fixtures client and sign_in_as
# from tests/conftest.py). The chat model is a test double standing in for
# the model's own judgement: the messages in GENERAL_MESSAGES are general
# and get a greeting with a stray citation marker; any other message is
# answered from the first source, repeating its secret marker so the tests
# can prove which document content reaches the model, or is not found

ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
FINANCE = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "finance")
HR = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "hr")
START = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


GREETING = "¡Hola! Soy NexaKnow. ¿En qué puedo ayudarte?"
NOT_FOUND = "No encontré eso en los documentos a los que tienes acceso."
GENERAL_MESSAGES = {
    "Hola", "Gracias", "Explain what RAG is", "¿Cuál es la capital de Australia?",
    "Give me information about operational processes", "travel budget explained",
}


class EchoingModel:
    def __init__(self):
        self.prompts = []
        self.systems = []
        self.fail = False
        # a fixed reply, when a test needs one whatever the sources
        self.reply = None
        # one embedder for every request, so tests can count its calls
        self.embeddings = FakeEmbeddings()

    def complete(self, system, user, max_tokens):
        if self.fail:
            raise ChatUnavailable()
        self.prompts.append(user)
        self.systems.append(system)
        if self.reply is not None:
            return self.reply
        question = user.split("Question: ", 1)[1].split("\n\nSources:", 1)[0]
        if question in GENERAL_MESSAGES:
            return f"GENERAL\n{GREETING} [2]"
        fact = re.search(r"\b([A-Z]+-SECRET) travel budget is (\d+) euros", user.split("\n\nSources:", 1)[1])
        if fact:
            return f"DOCUMENTS\nThe travel budget is {fact.group(1)} {fact.group(2)} euros [1]."
        return f"NOT_FOUND\n{NOT_FOUND}"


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


# permanent deletion (docs/decisions/0020): the real purge path, from a soft
# deletion through an early purge to run_purge, as the API runs it
def purge(engine, storage, ledger_dir, document_id):
    factory = create_session_factory(engine)
    with factory() as session:
        repository = SqlAlchemyDocumentRepository(session)
        repository.save(repository.get(document_id).soft_delete(
            ADMIN, datetime.now(UTC), timedelta(days=30), DeletionSource.DIRECT, "old"))
        session.commit()
    with factory() as session:
        request_early_purge(
            SqlAlchemyDocumentRepository(session), SqlAlchemyAuditLog(session), ADMIN, document_id, "old")
        session.commit()
    return run_purge(factory, storage, LocalPurgeLedger(ledger_dir), document_id, ADMIN.user_id)


# a purged document's content must never surface again: the answer built
# from it is hidden with its sources, and a follow-up in the same
# conversation never sends its text to the model (decisions 0020, 0029)
def test_a_purged_documents_content_never_returns_through_a_conversation(
    client, sign_in_as, model, migrated_engine, tmp_path
):
    storage = LocalDocumentStorage(tmp_path / "documents")
    factory = create_session_factory(migrated_engine)
    body = b"PURGED-SECRET travel budget is 7000 euros"
    file = StoredFile("purged.txt", "text/plain", len(body), "a" * 64, storage.put(body))
    document = submit_document(ADMIN, uuid4(), file, "finance", (FINANCE,), START)
    with factory() as session:
        SqlAlchemyDocumentRepository(session).save(document)
        session.commit()
    index_pending(factory, storage, FakeEmbeddings())

    sign_in_as("user_employee")
    answer = ask(client).json()
    conversation_id = answer["conversation_id"]
    reply = client.get(f"/ai/conversations/{conversation_id}").json()["messages"][1]
    assert "PURGED-SECRET" in answer["answer"]
    assert reply["hidden"] is False and "PURGED-SECRET" in reply["text"]
    assert [s["document_id"] for s in reply["sources"]] == [str(document.id)]
    assert "PURGED-SECRET" in model.prompts[-1]

    assert purge(migrated_engine, storage, tmp_path / "ledger", document.id) is PurgeOutcome.PURGED

    opened = client.get(f"/ai/conversations/{conversation_id}").json()
    question, reply = opened["messages"]
    assert question["text"] == "What is the travel budget?"  # their own words stay
    assert reply == {
        "speaker": "assistant", "text": None, "hidden": True, "grounded": None, "sources": [],
        "mode": "documents",
    }
    assert "PURGED-SECRET" not in str(opened) and str(document.id) not in str(opened)

    follow_up = ask(client, "And in dollars?", conversation_id)
    assert follow_up.status_code == 200
    assert "PURGED-SECRET" not in model.prompts[-1]
    assert "7000" not in model.prompts[-1]
    assert "PURGED-SECRET" not in str(follow_up.json())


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


# one answering path for every message (docs/decisions/0028)


@pytest.mark.parametrize("message", ["Hola", "Explain what RAG is", "¿Cuál es la capital de Australia?"])
def test_general_messages_get_a_natural_reply_without_sources(
    client, sign_in_as, model, corpus, migrated_engine, message
):
    sign_in_as("user_employee")

    body = ask(client, message).json()

    assert (body["mode"], body["answer"]) == ("general", GREETING)  # the stray [2] is removed
    assert (body["grounded"], body["sources"]) == (False, [])
    # one model call, with the one prompt; nothing relevant, so no document text
    assert model.systems == [SYSTEM_PROMPT]
    assert model.prompts[0].endswith("Sources:\n(none found)")
    assert "SECRET" not in model.prompts[0]
    assert ("user_employee", "ai.ask", "success") in events(migrated_engine)


# however the question is phrased, an organization question is answered
# from the caller's documents and cited
@pytest.mark.parametrize(
    "question", ["What is the travel budget?", "travel budget please", "Hola, ¿cuál es el travel budget?"]
)
def test_an_organization_question_is_answered_from_cited_documents(client, sign_in_as, model, corpus, question):
    sign_in_as("user_employee")

    body = ask(client, question).json()

    assert (body["mode"], body["grounded"]) == ("documents", True)
    assert body["answer"] == "The travel budget is FINANCE-SECRET 5000 euros [1]."
    assert [s["filename"] for s in body["sources"]] == ["finance.txt"]
    assert model.embeddings.queries == [question]


# without evidence the model says so in the user's language; no document
# text was sent and nothing is shown as sourced
def test_an_organization_question_without_evidence_is_refused(client, sign_in_as, model, corpus):
    sign_in_as("user_employee")

    body = ask(client, "¿Cuál es nuestra política de permisos parentales en Perú?").json()

    assert (body["mode"], body["grounded"], body["sources"]) == ("documents", False, [])
    assert body["answer"] == NOT_FOUND
    assert model.prompts[0].endswith("Sources:\n(none found)")


MIXED = "Explain travel budgets generally, and what is our travel budget?"


# a message that needs general knowledge and the documents is one answer,
# grounded in the cited document
def test_a_mixed_message_is_one_grounded_answer(client, sign_in_as, model, corpus, migrated_engine):
    sign_in_as("user_employee")

    body = ask(client, MIXED).json()

    assert (body["mode"], body["grounded"]) == ("documents", True)
    assert [s["filename"] for s in body["sources"]] == ["finance.txt"]
    [prompt] = model.prompts
    assert f"Question: {MIXED}" in prompt
    assert stored_messages(migrated_engine) == [(0, "user"), (1, "assistant")]


@pytest.mark.parametrize("follow_up", ["And in dollars?", "¿y en dólares?"])
def test_a_follow_up_keeps_the_document_context(client, sign_in_as, model, corpus, follow_up):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]  # a document answer

    body = ask(client, follow_up, conversation_id).json()

    assert (body["mode"], body["grounded"]) == ("documents", True)
    # the earlier question travels with it, so the follow-up is understood
    assert model.embeddings.queries[-1] == f"What is the travel budget?\n{follow_up}"
    assert "User: What is the travel budget?" in model.prompts[-1]


# switching topic and back within one conversation, in different languages
def test_topics_and_languages_can_switch_within_a_conversation(client, sign_in_as, model, corpus):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]

    general = ask(client, "¿Cuál es la capital de Australia?", conversation_id).json()
    back = ask(client, "travel budget please", conversation_id).json()

    assert general["mode"] == "general"
    assert (back["mode"], back["grounded"]) == ("documents", True)
    assert set(model.systems) == {SYSTEM_PROMPT}


def test_another_departments_documents_never_reach_the_model(client, sign_in_as, model, corpus):
    sign_in_as("user_other")  # hr: may see only hr.txt
    conversation_id = ask(client, "Hola").json()["conversation_id"]

    documents = ask(client, "What is the travel budget?", conversation_id).json()

    assert [s["filename"] for s in documents["sources"]] == ["hr.txt"]
    assert documents["answer"] == "The travel budget is HR-SECRET 3000 euros [1]."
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


# an answer that is not grounded was still written with the documents it was
# given: they are never shown as its sources, but once one is revoked the
# answer is hidden and never sent to the model again (decision 60)
def test_an_answer_given_a_document_is_hidden_once_that_document_is_revoked(
    client, sign_in_as, model, corpus, migrated_engine
):
    sign_in_as("user_employee")
    first = ask(client, "travel budget explained").json()
    assert "FINANCE-SECRET" in model.prompts[0]  # relevant, so it was given to the model
    assert (first["mode"], first["sources"]) == ("general", [])
    conversation_id = first["conversation_id"]
    assert client.get(f"/ai/conversations/{conversation_id}").json()["messages"][1]["sources"] == []

    move_to(migrated_engine, "user_employee", "hr")
    reply = client.get(f"/ai/conversations/{conversation_id}").json()["messages"][1]
    ask(client, "Gracias", conversation_id)

    assert (reply["hidden"], reply["text"]) == (True, None)
    assert GREETING not in model.prompts[-1].split("Question:")[0]


def test_general_questions_work_without_any_indexed_document(client, sign_in_as, model):
    sign_in_as("user_employee")  # no corpus: nothing approved, nothing indexed

    body = ask(client, "Give me information about operational processes").json()

    assert (body["mode"], body["answer"]) == ("general", GREETING)
    assert model.embeddings.calls == 0  # no authorized documents: nothing to search


def test_an_organization_question_without_any_indexed_document_is_refused(client, sign_in_as, model):
    sign_in_as("user_employee")

    body = ask(client, "What is our inventory procedure?").json()

    assert (body["mode"], body["grounded"], body["sources"], body["answer"]) == ("documents", False, [], NOT_FOUND)
    assert model.embeddings.calls == 0


LIMIT_ONE = SlidingWindowLimiter(1, 3600)


def test_every_message_is_rate_limited(client, sign_in_as, model, corpus):
    app.dependency_overrides[get_question_limiter] = lambda: LIMIT_ONE
    sign_in_as("user_employee")

    assert ask(client, "Hola").status_code == 200
    assert ask(client, "Hola").status_code == 429


# every document given to the model is stored with the answer, the cited
# ones marked (docs/decisions/0029). The Super Admin is given both the
# finance and the hr document for the travel budget; the test model cites
# only [1], so one is cited and the other only given
def stored_documents(engine) -> list[tuple]:
    with Session(engine) as session:
        record = session.scalars(
            select(ChatMessageRecord).where(ChatMessageRecord.speaker == "assistant")
            .order_by(ChatMessageRecord.position.desc())
        ).first()
        return [(s["document_id"], s["cited"]) for s in record.sources]


def soft_delete(engine, document_id):
    with Session(engine) as session:
        repository = SqlAlchemyDocumentRepository(session)
        repository.save(repository.get(document_id).soft_delete(
            ADMIN, datetime.now(UTC), timedelta(days=30), DeletionSource.DIRECT, "old"))
        session.commit()


def test_a_grounded_answer_stores_every_document_it_was_given_with_its_cited_flag(
    client, sign_in_as, model, corpus, migrated_engine
):
    sign_in_as("user_admin")

    body = ask(client).json()

    assert body["grounded"] is True
    stored = stored_documents(migrated_engine)
    assert {document for document, _ in stored} == {str(corpus["finance"].id), str(corpus["hr"].id)}
    [cited] = [document for document, flag in stored if flag]
    assert [s["document_id"] for s in body["sources"]] == [cited]  # shown: the cited one only


@pytest.mark.parametrize("revoked", ["cited", "uncited"])
def test_revoking_any_document_the_answer_was_given_hides_it(
    client, sign_in_as, model, corpus, migrated_engine, revoked
):
    sign_in_as("user_admin")
    conversation_id = ask(client).json()["conversation_id"]
    [target] = [UUID(document) for document, flag in stored_documents(migrated_engine) if flag is (revoked == "cited")]
    soft_delete(migrated_engine, target)

    reply = client.get(f"/ai/conversations/{conversation_id}").json()["messages"][1]
    ask(client, "And in dollars?", conversation_id)

    assert (reply["hidden"], reply["text"], reply["sources"]) == (True, None, [])
    # the hidden answer is never sent to the model again
    assert "SECRET" not in model.prompts[-1].split("Question:")[0]


def test_revoking_an_unrelated_document_leaves_the_answer_visible(
    client, sign_in_as, model, corpus, migrated_engine, tmp_path
):
    storage = LocalDocumentStorage(tmp_path / "documents")
    body = b"Visitor parking rules"
    file = StoredFile("parking.txt", "text/plain", len(body), "b" * 64, storage.put(body))
    unrelated = submit_document(ADMIN, uuid4(), file, "finance", (FINANCE,), START + timedelta(minutes=5))
    factory = create_session_factory(migrated_engine)
    with factory() as session:
        SqlAlchemyDocumentRepository(session).save(unrelated)
        session.commit()
    index_pending(factory, storage, FakeEmbeddings())
    sign_in_as("user_admin")
    conversation_id = ask(client).json()["conversation_id"]
    assert str(unrelated.id) not in {document for document, _ in stored_documents(migrated_engine)}

    soft_delete(migrated_engine, unrelated.id)
    reply = client.get(f"/ai/conversations/{conversation_id}").json()["messages"][1]

    assert reply["hidden"] is False
    assert reply["text"].startswith("The travel budget is")


def test_only_cited_sources_are_shown_when_a_conversation_is_reopened(
    client, sign_in_as, model, corpus, migrated_engine
):
    sign_in_as("user_admin")
    conversation_id = ask(client).json()["conversation_id"]

    reply = client.get(f"/ai/conversations/{conversation_id}").json()["messages"][1]

    assert len(stored_documents(migrated_engine)) == 2
    [cited] = [document for document, flag in stored_documents(migrated_engine) if flag]
    assert [s["document_id"] for s in reply["sources"]] == [cited]


# an answer stored before the flag existed held its cited documents only:
# it is shown with them, and hidden once one is revoked, as before
def test_a_legacy_answer_without_cited_flags_is_shown_and_hidden_as_before(
    client, sign_in_as, model, corpus, migrated_engine
):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]
    with Session(migrated_engine) as session:
        record = session.scalars(select(ChatMessageRecord).where(ChatMessageRecord.speaker == "assistant")).one()
        record.sources = [{k: v for k, v in s.items() if k != "cited"} for s in record.sources]
        session.commit()

    shown = client.get(f"/ai/conversations/{conversation_id}").json()["messages"][1]
    move_to(migrated_engine, "user_employee", "hr")
    hidden = client.get(f"/ai/conversations/{conversation_id}").json()["messages"][1]

    assert shown["hidden"] is False
    assert [s["filename"] for s in shown["sources"]] == ["finance.txt"]
    assert hidden["hidden"] is True


# general, "not found" and refused answers keep what they had: every source
# they were given is stored, none is cited, none is shown
@pytest.mark.parametrize(
    "reply", ["GENERAL\nTravel budgets cap trip costs.", "NOT_FOUND\nNo encontré eso.", "DOCUMENTS\nNo citation here."]
)
def test_answers_that_are_not_grounded_store_their_context_as_uncited(
    client, sign_in_as, model, corpus, migrated_engine, reply
):
    sign_in_as("user_employee")
    model.reply = reply

    body = ask(client).json()
    reopened = client.get(f"/ai/conversations/{body['conversation_id']}").json()["messages"][1]

    assert body["sources"] == [] and reopened["sources"] == []
    assert stored_documents(migrated_engine) == [(str(corpus["finance"].id), False)]


# an answer also depends on the documents behind the earlier answers sent to
# the model with it (docs/decisions/0030). The finance employee asks about
# the travel budget (finance.txt), then about visitor parking (parking.txt,
# also finance). The parking question is worded so that finance.txt is not
# retrieved for it, even searched after the travel question (bag-of-words
# similarity 0.23, below the test threshold of 0.30): finance.txt can only
# reach the later answers through the earlier answer in their prompt

PARKING_QUESTION = (
    "Visitor parking level in the Madrid office garage, for guests arriving by car with their own vehicles?"
)
PARKING_ANSWER = "DOCUMENTS\nVisitor parking is on level 2 [1]."
THANKS = "Thanks a lot, that was very helpful for planning"


@pytest.fixture
def parking(corpus, migrated_engine, tmp_path):
    storage = LocalDocumentStorage(tmp_path / "documents")
    body = b"PARKING-SECRET visitor parking is on level 2 of the Madrid office garage"
    file = StoredFile("parking.txt", "text/plain", len(body), "c" * 64, storage.put(body))
    document = submit_document(ADMIN, uuid4(), file, "finance", (FINANCE,), START + timedelta(minutes=5))
    factory = create_session_factory(migrated_engine)
    with factory() as session:
        SqlAlchemyDocumentRepository(session).save(document)
        session.commit()
    index_pending(factory, storage, FakeEmbeddings())
    return document


# the stored entries of each assistant message, oldest first
def answer_entries(engine) -> list[list[dict]]:
    with Session(engine) as session:
        return [
            r.sources for r in session.scalars(
                select(ChatMessageRecord).where(ChatMessageRecord.speaker == "assistant")
                .order_by(ChatMessageRecord.position)
            )
        ]


def inherited_ids(entries: list[dict]) -> set[str]:
    return {e["document_id"] for e in entries if e.get("kind") == "inherited"}


def numbered(entries: list[dict]) -> list[tuple]:
    return [(e["number"], e["document_id"], e["cited"]) for e in entries if "kind" not in e]


def conversation_part(prompt: str) -> str:
    return prompt.split("Question:")[0]


def test_a_follow_up_stores_the_documents_of_the_answers_in_its_prompt(
    client, sign_in_as, model, corpus, parking, migrated_engine
):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]
    model.reply = PARKING_ANSWER

    ask(client, PARKING_QUESTION, conversation_id)

    assert "FINANCE-SECRET 5000" in conversation_part(model.prompts[-1])  # the first answer was sent
    first, second = answer_entries(migrated_engine)
    assert inherited_ids(first) == set()  # a first answer inherits nothing
    # its own source keeps its number; the travel answer's document is
    # inherited, even though the topic changed
    assert numbered(second) == [(1, str(parking.id), True)]
    assert inherited_ids(second) == {str(corpus["finance"].id)}


def test_dependencies_are_transitive_when_the_first_answer_leaves_the_prompt(
    client, sign_in_as, model, corpus, parking, migrated_engine
):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]
    # long enough that the parking turn fills the history budget for the next
    # message, so the travel answer is left out of its prompt
    model.reply = "GENERAL\n" + "x" * (HISTORY_CHAR_BUDGET - len(PARKING_QUESTION) - 10)
    ask(client, PARKING_QUESTION, conversation_id)
    model.reply = "GENERAL\nYou are welcome."

    ask(client, THANKS, conversation_id)

    assert "FINANCE-SECRET" not in model.prompts[-1]
    assert "x" * 100 in conversation_part(model.prompts[-1])
    third = answer_entries(migrated_engine)[2]
    # finance.txt passes on through the parking answer, which inherited it
    assert inherited_ids(third) == {str(corpus["finance"].id)}


def test_revoking_an_inherited_document_hides_the_later_answer(
    client, sign_in_as, model, corpus, parking, migrated_engine
):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]
    model.reply = PARKING_ANSWER
    ask(client, PARKING_QUESTION, conversation_id)
    soft_delete(migrated_engine, corpus["finance"].id)  # parking.txt stays accessible

    messages = client.get(f"/ai/conversations/{conversation_id}").json()["messages"]
    model.reply = None
    ask(client, THANKS, conversation_id)

    assert [(m["speaker"], m["hidden"]) for m in messages] == [
        ("user", False), ("assistant", True), ("user", False), ("assistant", True),
    ]
    assert (messages[3]["text"], messages[3]["sources"]) == (None, [])
    # neither hidden answer is sent to the model again; the questions are
    conversation = conversation_part(model.prompts[-1])
    assert "FINANCE-SECRET" not in conversation and "level 2" not in conversation
    assert f"User: {PARKING_QUESTION}" in conversation


def test_revoking_an_unrelated_document_leaves_the_follow_up_visible(
    client, sign_in_as, model, corpus, parking, migrated_engine
):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]
    ask(client, THANKS, conversation_id)
    assert str(parking.id) not in {e["document_id"] for entries in answer_entries(migrated_engine) for e in entries}

    soft_delete(migrated_engine, parking.id)
    messages = client.get(f"/ai/conversations/{conversation_id}").json()["messages"]

    assert [m["hidden"] for m in messages] == [False, False, False, False]


def test_inherited_documents_are_never_shown_as_sources(
    client, sign_in_as, model, corpus, parking, migrated_engine
):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]
    model.reply = PARKING_ANSWER

    body = ask(client, PARKING_QUESTION, conversation_id).json()
    reopened = client.get(f"/ai/conversations/{conversation_id}").json()["messages"][3]

    assert inherited_ids(answer_entries(migrated_engine)[1]) == {str(corpus["finance"].id)}
    for shown in (body["sources"], reopened["sources"]):
        assert [(s["number"], s["filename"]) for s in shown] == [(1, "parking.txt")]


def test_a_document_given_again_is_kept_as_its_numbered_source_only(
    client, sign_in_as, model, corpus, migrated_engine
):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]

    ask(client, "And in dollars?", conversation_id)  # finance.txt is retrieved again

    second = answer_entries(migrated_engine)[1]
    assert second == [{"number": 1, "document_id": str(corpus["finance"].id), "location": None, "cited": True}]


# an earlier answer left out of the prompt passes nothing on, here after a
# change of topic: the travel answer is too long for the history budget
def test_an_answer_left_out_of_the_prompt_is_not_inherited(
    client, sign_in_as, model, corpus, parking, migrated_engine
):
    sign_in_as("user_employee")
    model.reply = "GENERAL\n" + "x" * (HISTORY_CHAR_BUDGET + 1)
    conversation_id = ask(client).json()["conversation_id"]
    assert numbered(answer_entries(migrated_engine)[0]) == [(1, str(corpus["finance"].id), False)]
    model.reply = PARKING_ANSWER

    ask(client, PARKING_QUESTION, conversation_id)

    assert "<conversation>" not in model.prompts[-1]  # the long answer did not fit; nothing was sent
    second = answer_entries(migrated_engine)[1]
    assert inherited_ids(second) == set()
    assert str(corpus["finance"].id) not in {e["document_id"] for e in second}


# every kind of answer passes on the documents it was given, and inherits
@pytest.mark.parametrize(
    "reply", ["GENERAL\nParking is easy to find.", "NOT_FOUND\nNo encontré eso.", "DOCUMENTS\nNo citation here."]
)
def test_general_not_found_and_refused_answers_inherit_and_pass_on(
    client, sign_in_as, model, corpus, parking, migrated_engine, reply
):
    sign_in_as("user_employee")
    model.reply = reply
    conversation_id = ask(client).json()["conversation_id"]  # given finance.txt, cites nothing

    ask(client, PARKING_QUESTION, conversation_id)

    first, second = answer_entries(migrated_engine)
    assert numbered(first) == [(1, str(corpus["finance"].id), False)]
    assert numbered(second) == [(1, str(parking.id), False)]
    assert inherited_ids(second) == {str(corpus["finance"].id)}


# a conversation stored before 0030 (and before the cited flag) is read with
# no inherited documents and can be continued; the new answer inherits from it
def test_a_legacy_conversation_is_shown_and_continued(
    client, sign_in_as, model, corpus, parking, migrated_engine
):
    sign_in_as("user_employee")
    conversation_id = ask(client).json()["conversation_id"]
    with Session(migrated_engine) as session:
        record = session.scalars(select(ChatMessageRecord).where(ChatMessageRecord.speaker == "assistant")).one()
        record.sources = [{k: v for k, v in s.items() if k != "cited"} for s in record.sources]
        session.commit()
    model.reply = PARKING_ANSWER

    response = ask(client, PARKING_QUESTION, conversation_id)
    messages = client.get(f"/ai/conversations/{conversation_id}").json()["messages"]

    assert response.status_code == 200
    assert [m["hidden"] for m in messages] == [False, False, False, False]
    assert [s["filename"] for s in messages[1]["sources"]] == ["finance.txt"]
    assert inherited_ids(answer_entries(migrated_engine)[1]) == {str(corpus["finance"].id)}
