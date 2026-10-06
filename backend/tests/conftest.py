import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.audit.domain.events import AuditEvent
from app.shared.infrastructure.config import load_environment
from app.shared.infrastructure.database import create_database_engine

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
