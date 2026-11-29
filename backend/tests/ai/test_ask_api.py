from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.adapters.inbound import api as ai_api
from app.ai.adapters.inbound.api import (
    get_chat_model_builder,
    get_configured,
    get_embeddings_builder,
    get_question_limiter,
)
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
from app.knowledge.infrastructure.indexing_runner import index_pending
from app.main import app
from app.shared.infrastructure.database import create_session_factory
from app.shared.infrastructure.rate_limit import SlidingWindowLimiter
from knowledge_support import FakeEmbeddings

# the real app on nexaknow_test (fixtures client and sign_in_as from
# tests/conftest.py); embeddings and the chat model are deterministic test
# doubles, so nothing reaches OpenAI. The model double records every prompt
# it receives, so the tests can prove which text reached it

ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
FINANCE = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "finance")
HR = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "hr")
START = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


class RecordingModel:
    def __init__(self):
        self.prompts = []

    def complete(self, system, user, max_tokens):
        self.prompts.append(user)
        return "According to the policy, the travel budget is listed in [1]."


@pytest.fixture
def model(client):
    recording = RecordingModel()
    app.dependency_overrides[get_chat_model_builder] = lambda: lambda: recording
    app.dependency_overrides[get_embeddings_builder] = lambda: FakeEmbeddings
    app.dependency_overrides[get_configured] = lambda: lambda: True
    app.dependency_overrides[get_question_limiter] = lambda: SlidingWindowLimiter(100, 3600)
    return recording


@pytest.fixture
def corpus(client, migrated_engine, tmp_path):
    storage = LocalDocumentStorage(tmp_path / "documents")
    factory = create_session_factory(migrated_engine)
    texts = {
        "finance": ("FINANCE-SECRET travel budget is 5000 euros", (FINANCE,)),
        "hr": ("HR-SECRET travel budget is 3000 euros", (HR,)),
        "deleted": ("DELETED-SECRET travel budget is 9000 euros", (FINANCE,)),
    }
    docs = {}
    for minute, (name, (text, rules)) in enumerate(texts.items()):
        body = text.encode()
        file = StoredFile(f"{name}.txt", "text/plain", len(body), "a" * 64, storage.put(body))
        docs[name] = submit_document(ADMIN, uuid4(), file, "finance", rules, START + timedelta(minutes=minute))
        with factory() as session:
            SqlAlchemyDocumentRepository(session).save(docs[name])
            session.commit()
    index_pending(factory, storage, FakeEmbeddings())
    with factory() as session:
        repository = SqlAlchemyDocumentRepository(session)
        repository.save(repository.get(docs["deleted"].id).soft_delete(
            ADMIN, datetime.now(UTC), timedelta(days=30), DeletionSource.DIRECT, "old"))
        session.commit()
    return docs


def ask(client, question="What is the travel budget?"):
    return client.post("/ai/ask", json={"question": question})


def test_an_employee_gets_an_answer_from_their_documents_only(client, sign_in_as, model, corpus):
    sign_in_as("user_employee")

    response = ask(client)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    body = response.json()
    assert body["grounded"] is True
    assert body["mode"] == "documents"
    assert [s["filename"] for s in body["sources"]] == ["finance.txt"]
    assert "score" not in body["sources"][0]  # no relevance numbers for users
    # the model received only authorized text: never another department's
    # document and never a deleted one
    prompt = "\n".join(model.prompts)
    assert "FINANCE-SECRET" in prompt
    assert "HR-SECRET" not in prompt
    assert "DELETED-SECRET" not in prompt


# the Super Admin (department it) draws on every approved document, finance
# and hr included, but never on a deleted one (docs/decisions/0027)
def test_the_super_admin_gets_answers_from_every_approved_document(client, sign_in_as, model, corpus):
    sign_in_as("user_admin")

    body = ask(client).json()

    assert (body["mode"], body["grounded"]) == ("documents", True)
    assert body["sources"][0]["filename"] in {"finance.txt", "hr.txt"}
    prompt = "\n".join(model.prompts)
    assert "FINANCE-SECRET" in prompt and "HR-SECRET" in prompt
    assert "DELETED-SECRET" not in prompt


def test_the_super_admin_gets_no_answer_once_every_document_is_deleted(
    client, sign_in_as, model, corpus, migrated_engine
):
    with Session(migrated_engine) as session:
        repository = SqlAlchemyDocumentRepository(session)
        for name in ("finance", "hr"):
            repository.save(repository.get(corpus[name].id).soft_delete(
                ADMIN, datetime.now(UTC), timedelta(days=30), DeletionSource.DIRECT, "old"))
        session.commit()
    sign_in_as("user_admin")

    body = ask(client).json()

    assert (body["grounded"], body["sources"]) == (False, [])
    # nothing left to retrieve: the model is given no document text, and its
    # citation of a source that was never provided is refused
    [prompt] = model.prompts
    assert prompt.endswith("Sources:\n(none found)") and "SECRET" not in prompt


def test_another_department_sees_only_its_own_documents(client, sign_in_as, model, corpus):
    sign_in_as("user_other")

    body = ask(client).json()

    assert [s["filename"] for s in body["sources"]] == ["hr.txt"]
    assert "FINANCE-SECRET" not in "\n".join(model.prompts)


def test_without_evidence_the_model_gets_no_document_text_and_nothing_is_sourced(
    client, sign_in_as, model, corpus
):
    sign_in_as("user_employee")

    body = ask(client, "What is the parental leave policy in Peru?").json()

    assert body["grounded"] is False
    assert body["mode"] == "documents"
    assert body["sources"] == []
    [prompt] = model.prompts
    assert prompt.endswith("Sources:\n(none found)") and "SECRET" not in prompt


def test_the_browser_cannot_choose_role_or_department(client, sign_in_as, model, corpus):
    sign_in_as("user_employee")

    response = client.post(
        "/ai/ask", json={"question": "travel budget", "role": "super_admin", "department": "hr"}
    )

    assert [s["filename"] for s in response.json()["sources"]] == ["finance.txt"]


def test_questions_are_audited_without_their_text(client, sign_in_as, model, corpus, migrated_engine):
    sign_in_as("user_employee")
    ask(client, "What is the travel budget for my salary band?")

    with Session(migrated_engine) as session:
        events = [(e.actor_id, e.action, e.outcome, e.target_id)
                  for e in session.scalars(select(AuditEventRecord)) if e.action == "ai.ask"]
    assert events == [("user_employee", "ai.ask", "success", None)]


def test_not_configured_is_reported_honestly(client, sign_in_as):
    app.dependency_overrides[get_chat_model_builder] = lambda: lambda: None
    sign_in_as("user_employee")

    response = ask(client)

    assert response.status_code == 503
    assert response.json() == {"detail": "The Copilot is not configured"}
    assert client.get("/ai/status").json() == {"configured": False}


def test_questions_are_rate_limited_per_user(client, sign_in_as, model, corpus):
    app.dependency_overrides[get_question_limiter] = lambda: limiter
    limiter = SlidingWindowLimiter(2, 3600)
    sign_in_as("user_employee")

    codes = [ask(client).status_code for _ in range(3)]

    assert codes == [200, 200, 429]


def test_unprovisioned_and_unauthenticated_callers_are_refused(client, sign_in_as, model, monkeypatch):
    sign_in_as("user_not_in_database")
    assert ask(client).status_code == 403
    app.dependency_overrides.pop(__import__(
        "app.identity.adapters.inbound.authentication", fromlist=["get_authenticated_user_id"]
    ).get_authenticated_user_id)
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "http://localhost:5173")
    assert ask(client).status_code == 401


def test_status_needs_a_signed_in_user(client, sign_in_as):
    sign_in_as("user_employee")

    assert client.get("/ai/status").status_code == 200


def test_module_has_a_default_limiter():
    ai_api._LIMITER = None
    assert ai_api.get_question_limiter() is ai_api.get_question_limiter()
