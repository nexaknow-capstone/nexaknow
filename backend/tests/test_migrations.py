import io
import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.ai.adapters.outbound.persistence.models import ChatMessageRecord, ChatSessionRecord
from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.documents.adapters.outbound.persistence.models import (
    DeletionRequestRecord,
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

    assert script.get_heads() == ["0009"]


@pytest.mark.parametrize(
    "model",
    [
        DocumentAccessRuleRecord, DeletionRequestRecord,
        ChatSessionRecord, ChatMessageRecord,
    ],
)
def test_upgrade_creates_each_table_exactly_as_its_model(monkeypatch, model):
    sql = offline_sql(monkeypatch, "upgrade", "head")
    expected = CreateTable(model.__table__).compile(dialect=postgresql.dialect())

    assert " ".join(str(expected).split()) in sql


# users is created in 0001, gets job_title in 0004 and disabled_at in 0007;
# together they must give exactly the columns of UserRecord
def test_upgrade_builds_the_users_table_as_its_model(monkeypatch):
    sql = offline_sql(monkeypatch, "upgrade", "head")

    assert (
        "CREATE TABLE users ( id VARCHAR NOT NULL, role VARCHAR NOT NULL, "
        "department VARCHAR NOT NULL, PRIMARY KEY (id) )"
    ) in sql
    assert "ALTER TABLE users ADD COLUMN job_title VARCHAR(100)" in sql
    assert "ALTER TABLE users ADD COLUMN disabled_at TIMESTAMP WITH TIME ZONE" in sql
    assert [c.name for c in UserRecord.__table__.columns] == [
        "id", "role", "department", "job_title", "disabled_at"
    ]
    assert str(UserRecord.__table__.c.job_title.type) == "VARCHAR(100)"


# audit_events is created in 0002 and gets department in 0009; together
# they must give exactly the columns of AuditEventRecord
def test_upgrade_builds_the_audit_events_table_as_its_model(monkeypatch):
    sql = offline_sql(monkeypatch, "upgrade", "head")

    assert (
        "CREATE TABLE audit_events ( id UUID NOT NULL, occurred_at TIMESTAMP WITH TIME ZONE NOT NULL, "
        "actor_id VARCHAR NOT NULL, action VARCHAR NOT NULL, outcome VARCHAR NOT NULL, "
        "target_id VARCHAR, PRIMARY KEY (id) )"
    ) in sql
    assert "ALTER TABLE audit_events ADD COLUMN department VARCHAR" in sql
    assert [c.name for c in AuditEventRecord.__table__.columns] == [
        "id", "occurred_at", "actor_id", "action", "outcome", "target_id", "department"
    ]


# docs/decisions/0035: additive only; every existing event keeps NULL, and
# nothing is backfilled or changed
def test_upgrade_to_0009_only_adds_a_nullable_department(monkeypatch):
    sql = offline_sql(monkeypatch, "upgrade", "0008:0009")

    assert "ALTER TABLE audit_events ADD COLUMN department VARCHAR" in sql
    assert "NOT NULL" not in sql.split("ADD COLUMN department")[1].split(";")[0]
    # Alembic's own version bookkeeping aside, no statement touches rows
    changes = [s for s in sql.split(";") if "alembic_version" not in s]
    for statement in ("DROP", "UPDATE", "INSERT", "DELETE", "CREATE TABLE"):
        assert not any(statement in s for s in changes), statement


# on a real database: an event stored before 0009 is unchanged by it, keeps
# NULL, and survives the downgrade (docs/decisions/0035)
def test_0009_preserves_existing_audit_events(monkeypatch):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("needs a test PostgreSQL (TEST_DATABASE_URL)")
    monkeypatch.setenv("DATABASE_URL", url)
    engine = create_engine(url)
    columns = "id, occurred_at, actor_id, action, outcome, target_id"
    try:
        command.upgrade(alembic_config(), "0008")
        with engine.begin() as connection:
            connection.execute(text(
                "INSERT INTO audit_events VALUES ('6f1c2b8e-0d4a-4b6c-8e7f-9a0b1c2d3e4f', "
                "'2026-10-22 09:00:00+00', 'user_admin', 'document.approve', 'success', 'doc-1')"
            ))
            before = connection.execute(text(f"SELECT {columns} FROM audit_events")).all()

        command.upgrade(alembic_config(), "0009")
        with engine.connect() as connection:
            after = connection.execute(text(f"SELECT {columns}, department FROM audit_events")).all()
        assert [tuple(row) for row in after] == [(*before[0], None)]

        command.downgrade(alembic_config(), "0008")
        with engine.connect() as connection:
            assert connection.execute(text(f"SELECT {columns} FROM audit_events")).all() == before
    finally:
        command.downgrade(alembic_config(), "base")
        engine.dispose()


def test_downgrade_of_0009_drops_only_the_department_column(monkeypatch):
    sql = offline_sql(monkeypatch, "downgrade", "0009:0008")

    assert "ALTER TABLE audit_events DROP COLUMN department" in sql
    assert "DROP TABLE" not in sql


# additive and reversible: existing users get NULL, which means active
def test_upgrade_to_0007_only_adds_the_disabled_at_column(monkeypatch):
    sql = offline_sql(monkeypatch, "upgrade", "0006:0007")

    assert "ALTER TABLE users ADD COLUMN disabled_at TIMESTAMP WITH TIME ZONE" in sql
    assert "NOT NULL" not in sql.split("ADD COLUMN disabled_at")[1].split(";")[0]
    assert "DROP" not in sql


# conversation history (docs/decisions/0024): two new tables, nothing else
def test_upgrade_to_0008_only_creates_the_chat_tables(monkeypatch):
    sql = offline_sql(monkeypatch, "upgrade", "0007:0008")

    assert "CREATE TABLE chat_sessions" in sql
    assert "CREATE TABLE chat_messages" in sql
    assert "ON DELETE CASCADE" in sql
    assert "DROP" not in sql
    assert "ALTER TABLE" not in sql


def test_downgrade_of_0008_drops_only_the_chat_tables(monkeypatch):
    sql = offline_sql(monkeypatch, "downgrade", "0008:0007")

    assert "DROP TABLE chat_messages" in sql
    assert "DROP TABLE chat_sessions" in sql
    assert sql.count("DROP TABLE") == 2


def test_downgrade_of_0007_drops_only_the_disabled_at_column(monkeypatch):
    sql = offline_sql(monkeypatch, "downgrade", "0007:0006")

    assert "ALTER TABLE users DROP COLUMN disabled_at" in sql
    assert "DROP TABLE" not in sql


DELETION_COLUMNS = [
    "deleted_at", "deleted_by", "deletion_source", "delete_reason", "purge_after",
    "purge_state", "purge_requested_at", "purge_requested_by", "purge_reason",
    "purge_started_at", "purge_attempts", "last_purge_attempt_at", "last_purge_error",
]


# documents is created in 0003 and gains its deletion columns in 0005;
# together they must give exactly the columns of DocumentRecord
def test_upgrade_builds_the_documents_table_as_its_model(monkeypatch):
    sql = offline_sql(monkeypatch, "upgrade", "head")

    assert "CREATE TABLE documents (" in sql
    for column in DELETION_COLUMNS:
        assert f"ALTER TABLE documents ADD COLUMN {column} " in sql
    assert [c.name for c in DocumentRecord.__table__.columns] == [
        "id", "filename", "content_type", "size_bytes", "sha256", "storage_key",
        "owning_department", "uploaded_by", "uploaded_at", "status", "reviewed_by",
        "reviewed_at", *DELETION_COLUMNS,
    ]


def test_upgrade_to_0005_only_adds(monkeypatch):
    sql = offline_sql(monkeypatch, "upgrade", "0004:0005")

    assert "DROP" not in sql
    assert "UPDATE documents" not in sql
    assert "CREATE TABLE document_deletion_requests" in sql
    assert "CREATE UNIQUE INDEX ux_deletion_requests_one_pending" in sql
    assert "WHERE status = 'pending'" in sql


def test_downgrade_of_0005_removes_only_the_deletion_lifecycle(monkeypatch):
    sql = offline_sql(monkeypatch, "downgrade", "0005:0004")

    assert "DROP TABLE document_deletion_requests" in sql
    for column in DELETION_COLUMNS:
        assert f"ALTER TABLE documents DROP COLUMN {column}" in sql
    assert "DROP TABLE documents" not in sql


def test_upgrade_to_0006_adds_pgvector_chunks_and_index_states(monkeypatch):
    sql = offline_sql(monkeypatch, "upgrade", "0005:0006")

    assert "CREATE EXTENSION IF NOT EXISTS vector" in sql
    assert "embedding vector(1536) NOT NULL" in sql
    assert "GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED" in sql
    assert "USING hnsw (embedding vector_cosine_ops)" in sql
    assert "USING gin (content_tsv)" in sql
    assert "CREATE TABLE document_index_states" in sql
    assert sql.count("ON DELETE CASCADE") >= 2
    assert "DROP" not in sql


def test_downgrade_of_0006_drops_only_the_knowledge_tables(monkeypatch):
    sql = offline_sql(monkeypatch, "downgrade", "0006:0005")

    assert "DROP TABLE document_chunks" in sql
    assert "DROP TABLE document_index_states" in sql
    assert "DROP TABLE documents" not in sql
    assert "DROP EXTENSION" not in sql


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
    assert set(columns) == {"id", "role", "department", "job_title", "disabled_at"}
    # only the job title and disabled_at are optional; role and department
    # stay required
    assert {name: c["nullable"] for name, c in columns.items()} == {
        "id": False, "role": False, "department": False, "job_title": True,
        "disabled_at": True,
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
        "department": True,
    }

    documents = {c["name"]: c["nullable"] for c in inspect(engine).get_columns("documents")}
    # every deletion column is optional except the attempt counter
    optional = {"reviewed_by", "reviewed_at", *DELETION_COLUMNS} - {"purge_attempts"}
    assert documents == {
        name: name in optional
        for name in (
            "id", "filename", "content_type", "size_bytes", "sha256", "storage_key",
            "owning_department", "uploaded_by", "uploaded_at", "status",
            "reviewed_by", "reviewed_at", *DELETION_COLUMNS,
        )
    }
    requests = {c["name"]: c["nullable"] for c in inspect(engine).get_columns("document_deletion_requests")}
    assert requests == {
        "id": False, "document_id": False, "requested_by": False, "requested_at": False,
        "reason": False, "status": False, "resolution": True, "decided_by": True,
        "decided_at": True,
    }
    rules = {c["name"]: c["nullable"] for c in inspect(engine).get_columns("document_access_rules")}
    assert rules == dict.fromkeys(
        ("document_id", "position", "effect", "subject_type", "subject_value"), False
    )

    chunks = {c["name"] for c in inspect(engine).get_columns("document_chunks")}
    assert chunks == {"id", "document_id", "position", "content", "location", "embedding", "content_tsv"}

    messages = {c["name"]: c["nullable"] for c in inspect(engine).get_columns("chat_messages")}
    assert messages == {
        "session_id": False, "position": False, "speaker": False, "content": False,
        "grounded": True, "sources": False, "created_at": False,
    }

    command.downgrade(alembic_config(), "base")
    for table in (
        "users", "audit_events", "documents", "document_access_rules",
        "document_deletion_requests", "document_chunks", "document_index_states",
        "chat_sessions", "chat_messages",
    ):
        assert not inspect(engine).has_table(table)
