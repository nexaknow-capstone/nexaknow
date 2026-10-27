import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.ai.adapters.outbound.persistence.models import ChatSessionRecord
from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.audit.domain.events import AuditEvent
from app.documents.adapters.outbound.persistence.models import (
    DocumentAccessRuleRecord,
    DocumentRecord,
)
from app.identity.adapters.inbound.authentication import get_authenticated_user_id
from app.identity.adapters.outbound.persistence.models import UserRecord
from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.domain.users import Role, User
from app.main import app
from app.shared.infrastructure.config import load_environment
from app.shared.infrastructure.database import create_database_engine

# tests never reach paid or background services, whatever .env holds: set
# before .env is loaded (variables already set win), so the provider is
# OpenAI with an empty key, the Gemini key is empty too,
# and the background workers stay off; tests inject test doubles
os.environ["OPENAI_API_KEY"] = ""
os.environ["AI_PROVIDER"] = "openai"
os.environ["GEMINI_API_KEY"] = ""
os.environ["KNOWLEDGE_INDEXING_ENABLED"] = "false"
os.environ["DOCUMENT_PURGE_WORKER_ENABLED"] = "false"

# load the repository-root .env before reading test settings, so the tests
# see the same configuration as the app regardless of import order
load_environment()
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


# in-memory stand-in for the AuditLog port, shared by Audit and Identity
# tests; keeps every recorded event in a list
class FakeAuditLog:
    def __init__(self):
        self.events: list[AuditEvent] = []

    def record(self, event: AuditEvent) -> None:
        self.events.append(event)


@pytest.fixture
def fake_audit_log():
    return FakeAuditLog()


# migrates the disposable test database once per test module, and returns
# it to an empty schema afterwards; skips when no test database is set
@pytest.fixture(scope="module")
def migrated_engine():
    if not TEST_DATABASE_URL:
        pytest.skip("needs a test PostgreSQL (TEST_DATABASE_URL)")
    config = Config(str(ALEMBIC_INI))
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", TEST_DATABASE_URL)
        command.upgrade(config, "head")
        engine = create_database_engine(TEST_DATABASE_URL)
        yield engine
        engine.dispose()
        command.downgrade(config, "base")


# users seeded for API tests (Identity and Documents); ids use Clerk's user
# id format, since users.id stores the Clerk user id
SEEDED_USERS = (
    User(id="user_admin", role=Role.SUPER_ADMIN, department="it"),
    User(id="user_manager", role=Role.MANAGER, department="finance"),
    User(id="user_employee", role=Role.EMPLOYEE, department="finance"),
    User(id="user_other", role=Role.EMPLOYEE, department="hr"),
)


# seeds the migrated test database, runs the real app against it, and
# afterwards removes all conversations, documents, audit events, users and
# authentication overrides
@pytest.fixture
def client(migrated_engine, monkeypatch):
    with Session(migrated_engine) as session:
        repository = SqlAlchemyUserRepository(session)
        for user in SEEDED_USERS:
            repository.save(user)
        session.commit()

    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    with Session(migrated_engine) as session:
        # messages cascade with their conversation; chunks, index states and
        # deletion requests with their document
        session.execute(delete(ChatSessionRecord))
        session.execute(delete(DocumentAccessRuleRecord))
        session.execute(delete(DocumentRecord))
        session.execute(delete(AuditEventRecord))
        session.execute(delete(UserRecord))
        session.commit()


# replaces Clerk verification at the authentication boundary only;
# everything after it (repository, use case, domain rule) is real
@pytest.fixture
def sign_in_as():
    def sign_in(user_id: str) -> None:
        app.dependency_overrides[get_authenticated_user_id] = lambda: user_id

    return sign_in
