import io
import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.documents.adapters.outbound.persistence.models import (
    DocumentAccessRuleRecord,
    DocumentRecord,
)
from app.identity.adapters.outbound.persistence.models import UserRecord

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
OFFLINE_URL = "postgresql+psycopg://user:password@localhost/offline"


def alembic_config(output: io.StringIO | None = None) -> Config:
    return Config(str(ALEMBIC_INI), output_buffer=output)


def offline_sql(monkeypatch, direction: str, revisions: str) -> str:
    monkeypatch.setenv("DATABASE_URL", OFFLINE_URL)
    output = io.StringIO()
    getattr(command, direction)(alembic_config(output), revisions, sql=True)
    return " ".join(output.getvalue().split())


def test_migration_history_has_a_single_head():
    script = ScriptDirectory.from_config(alembic_config())

    assert script.get_heads() == ["0004"]


@pytest.mark.parametrize("model", [AuditEventRecord, DocumentRecord, DocumentAccessRuleRecord])
def test_upgrade_creates_each_table_exactly_as_its_model(monkeypatch, model):
    sql = offline_sql(monkeypatch, "upgrade", "head")
    expected = CreateTable(model.__table__).compile(dialect=postgresql.dialect())

    assert " ".join(str(expected).split()) in sql


# users is created in 0001 and gets job_title in 0004; together they must
# give exactly the columns of UserRecord
def test_upgrade_builds_the_users_table_as_its_model(monkeypatch):
    sql = offline_sql(monkeypatch, "upgrade", "head")

    assert (
        "CREATE TABLE users ( id VARCHAR NOT NULL, role VARCHAR NOT NULL, "
        "department VARCHAR NOT NULL, PRIMARY KEY (id) )"
    ) in sql
    assert "ALTER TABLE users ADD COLUMN job_title VARCHAR(100)" in sql
    assert [c.name for c in UserRecord.__table__.columns] == [
        "id", "role", "department", "job_title"
    ]
    assert str(UserRecord.__table__.c.job_title.type) == "VARCHAR(100)"


def test_upgrade_to_0004_only_adds_the_job_title_column(monkeypatch):
    sql = offline_sql(monkeypatch, "upgrade", "0003:0004")

    assert "ALTER TABLE users ADD COLUMN job_title VARCHAR(100)" in sql
    assert "DROP" not in sql
    assert "UPDATE users" not in sql


def test_downgrade_drops_users_table(monkeypatch):
    sql = offline_sql(monkeypatch, "downgrade", "0001:base")

    assert "DROP TABLE users" in sql


def test_downgrade_of_0002_drops_only_audit_events(monkeypatch):
    sql = offline_sql(monkeypatch, "downgrade", "0002:0001")

    assert "DROP TABLE audit_events" in sql
    assert "DROP TABLE users" not in sql


def test_downgrade_of_0004_drops_only_the_job_title_column(monkeypatch):
    sql = offline_sql(monkeypatch, "downgrade", "0004:0003")

    assert "ALTER TABLE users DROP COLUMN job_title" in sql
    assert "DROP TABLE" not in sql


def test_downgrade_of_0003_drops_only_the_documents_tables(monkeypatch):
    sql = offline_sql(monkeypatch, "downgrade", "0003:0002")

    assert "DROP TABLE document_access_rules" in sql
    assert "DROP TABLE documents" in sql
    assert "DROP TABLE audit_events" not in sql
    assert "DROP TABLE users" not in sql


# applies the migration to a real, disposable PostgreSQL database;
# skipped unless TEST_DATABASE_URL points at one
@pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"), reason="needs a test PostgreSQL"
)
def test_migration_upgrades_and_downgrades_a_real_database(monkeypatch):
    url = os.environ["TEST_DATABASE_URL"]
    monkeypatch.setenv("DATABASE_URL", url)
    engine = create_engine(url)

    command.upgrade(alembic_config(), "head")
    columns = {c["name"]: c for c in inspect(engine).get_columns("users")}
    assert set(columns) == {"id", "role", "department", "job_title"}
    # only the job title is optional; role and department stay required
    assert {name: c["nullable"] for name, c in columns.items()} == {
        "id": False, "role": False, "department": False, "job_title": True
    }
    assert columns["job_title"]["type"].length == 100

    audit = {c["name"]: c["nullable"] for c in inspect(engine).get_columns("audit_events")}
    assert audit == {
        "id": False,
        "occurred_at": False,
        "actor_id": False,
        "action": False,
        "outcome": False,
        "target_id": True,
    }

    documents = {c["name"]: c["nullable"] for c in inspect(engine).get_columns("documents")}
    optional = {"reviewed_by", "reviewed_at"}
    assert documents == {
        name: name in optional
        for name in (
            "id", "filename", "content_type", "size_bytes", "sha256", "storage_key",
            "owning_department", "uploaded_by", "uploaded_at", "status",
            "reviewed_by", "reviewed_at",
        )
    }
    rules = {c["name"]: c["nullable"] for c in inspect(engine).get_columns("document_access_rules")}
    assert rules == dict.fromkeys(
        ("document_id", "position", "effect", "subject_type", "subject_value"), False
    )

    command.downgrade(alembic_config(), "base")
    for table in ("users", "audit_events", "documents", "document_access_rules"):
        assert not inspect(engine).has_table(table)
