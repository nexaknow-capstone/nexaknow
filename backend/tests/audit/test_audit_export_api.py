import csv
import io
import re
import zipfile
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.audit.application.export_audit_events as export_module
from app.audit.adapters.outbound.persistence.audit_log import SqlAlchemyAuditLog
from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.audit.domain.events import AuditEvent, AuditOutcome
from app.audit.infrastructure.dependencies import get_export_limiter
from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
)
from app.documents.domain.access_policy import ActorRole, Principal
from app.documents.domain.documents import StoredFile, submit_document
from app.identity.application.ports import Contact
from app.identity.infrastructure.dependencies import get_contact_directory
from app.main import app
from app.shared.infrastructure.rate_limit import SlidingWindowLimiter

# POST /audit/events/export (docs/decisions/0036) on the real app and the
# test PostgreSQL; only Clerk (sign-in and the names directory) is replaced.
# Seeded users: user_admin (Super Admin, it), user_manager (Manager,
# finance), user_employee (finance) and user_other (hr)

START = datetime(2026, 10, 22, 9, 0, tzinfo=UTC)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
NAMES = {"user_admin": "Alex Reyes", "user_manager": "Priya Nair", "user_employee": "Sam Doyle"}


class Directory:
    def contacts_for(self, user_ids):
        return {i: Contact(name=NAMES[i], email=None) for i in user_ids if i in NAMES}


# a fresh limit and the names directory for every test
@pytest.fixture(autouse=True)
def services(client):
    app.dependency_overrides[get_export_limiter] = lambda: SlidingWindowLimiter(10, 3600)
    app.dependency_overrides[get_contact_directory] = lambda: Directory()


def seed(engine, *events):
    with Session(engine) as session:
        log = SqlAlchemyAuditLog(session)
        for e in events:
            log.record(e)
        session.commit()


def event(minute, action="document.upload", outcome=AuditOutcome.SUCCESS, actor="user_manager", target=None):
    return AuditEvent(uuid4(), START + timedelta(minutes=minute), actor, action, outcome, target)


def exports(engine):
    with Session(engine) as session:
        return [
            (r.actor_id, r.outcome, r.target_id, r.department)
            for r in session.scalars(select(AuditEventRecord).where(AuditEventRecord.action == "audit.export"))
        ]


def export(client, **body):
    return client.post("/audit/events/export", json={"format": "csv", **body})


def csv_rows(response):
    return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))


def test_openapi_documents_a_post_with_a_json_body():
    operation = app.openapi()["paths"]["/audit/events/export"]["post"]

    assert {"200", "403", "422", "429"} <= set(operation["responses"])
    assert "requestBody" in operation and "parameters" not in operation


# every matching event, beyond the screen's 200, as a downloadable file
def test_a_super_admin_exports_every_matching_event_as_csv(client, sign_in_as, migrated_engine):
    seed(migrated_engine, *[event(minute) for minute in range(250)])
    sign_in_as("user_admin")

    response = export(client)

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["Cache-Control"] == "no-store"
    assert re.fullmatch(
        r'attachment; filename="nexaknow-audit-report-\d{8}-\d{4}\.csv"', response.headers["Content-Disposition"]
    )
    assert response.headers["X-Report-Events"] == "250"
    rows = csv_rows(response)
    assert len(rows) == 251
    assert rows[1] == ["2026-10-22 13:09:00", "Priya Nair", "Finance", "Document uploaded", "Success", "—"]
    # the export itself is audited once, with the actor's department
    assert exports(migrated_engine) == [("user_admin", "success", None, "it")]


def test_the_report_follows_every_filter(client, sign_in_as, migrated_engine):
    seed(
        migrated_engine,
        event(1, "document.approve", AuditOutcome.DENIED),
        event(2, "document.approve", AuditOutcome.DENIED, actor="user_admin"),
        event(3, "document.approve"),
        event(4, "document.upload", AuditOutcome.DENIED),
        event(90, "document.approve", AuditOutcome.DENIED),
    )
    sign_in_as("user_admin")

    response = export(
        client, action="document.approve", outcome="denied", actor="user_manager", department="finance",
        **{"from": "2026-10-22T09:00:00Z", "to": "2026-10-22T10:00:00Z"},
    )

    assert response.status_code == 200
    assert csv_rows(response)[1:] == [
        ["2026-10-22 09:01:00", "Priya Nair", "Finance", "Document approved", "Denied", "—"],
    ]


def test_a_genuine_xlsx_names_documents_and_describes_the_report(client, sign_in_as, migrated_engine):
    admin = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
    named = submit_document(
        admin, uuid4(), StoredFile("=HYPERLINK(\"x\").pdf", "application/pdf", 10, "a" * 64, uuid4().hex),
        "finance", (), START,
    )
    with Session(migrated_engine) as session:
        SqlAlchemyDocumentRepository(session).save(named)
        session.commit()
    seed(migrated_engine, event(1, "document.download", target=str(named.id)), event(2, "document.purge", target=str(uuid4())))
    sign_in_as("user_admin")

    response = client.post("/audit/events/export", json={"format": "xlsx", "department": "finance"})

    assert response.status_code == 200
    assert response.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert response.headers["Content-Disposition"].endswith('.xlsx"')
    assert zipfile.is_zipfile(io.BytesIO(response.content))
    workbook = load_workbook(io.BytesIO(response.content))
    rows = list(workbook["Audit events"].values)
    assert [row[5] for row in rows[1:]] == ["Document no longer available", "'=HYPERLINK(\"x\").pdf"]
    about = dict(list(workbook["About this report"].values)[1:])
    assert (about["Generated by"], about["Events"], about["Department"]) == ("Alex Reyes", "2", "Finance")


# no Clerk id, UUID or stored action name in either file
@pytest.mark.parametrize("file_format", ["csv", "xlsx"])
def test_no_identifier_appears_in_the_file(client, sign_in_as, migrated_engine, file_format):
    seed(
        migrated_engine,
        event(1, "user.access_change", actor="user_admin", target="user_employee"),
        event(2, "document.download", target=str(uuid4())),
        event(3, "ai.conversation_delete", actor="user_employee", target=str(uuid4())),
    )
    sign_in_as("user_admin")

    response = client.post(
        "/audit/events/export", json={"format": file_format, "actor": "user_admin", "action": "user.access_change"},
    )

    if file_format == "csv":
        text = response.content.decode("utf-8-sig")
    else:
        workbook = load_workbook(io.BytesIO(response.content))
        text = "\n".join(str(v) for s in workbook.worksheets for row in s.values for v in row if v is not None)
    assert "Sam Doyle" in text and "Alex Reyes" in text
    assert not UUID.search(text)
    for identifier in ("user_admin", "user_employee", "user.access_change", "document.download"):
        assert identifier not in text


@pytest.mark.parametrize("caller", ["user_manager", "user_employee", "user_not_in_database"])
def test_anyone_else_is_refused_and_the_attempt_is_audited(client, sign_in_as, migrated_engine, caller):
    seed(migrated_engine, event(1))
    sign_in_as(caller)

    response = export(client)

    assert response.status_code == 403
    assert response.json() == {"detail": "Audit access not allowed"}
    assert response.headers["Cache-Control"] == "no-store"
    assert [(actor, outcome) for actor, outcome, _, _ in exports(migrated_engine)] == [(caller, "denied")]


def test_more_events_than_the_cap_are_refused_not_truncated(client, sign_in_as, migrated_engine, monkeypatch):
    monkeypatch.setattr(export_module, "MAX_EXPORT_EVENTS", 5)
    seed(migrated_engine, *[event(minute) for minute in range(6)])
    sign_in_as("user_admin")

    response = export(client)

    assert response.status_code == 422
    assert response.json() == {
        "detail": "More than 10000 events match these filters. Narrow them to export a report."
    }
    assert exports(migrated_engine) == [("user_admin", "failed", None, "it")]
    # narrowed to the cap, the same report is produced in full
    assert export(client, **{"to": "2026-10-22T09:05:00Z"}).headers["X-Report-Events"] == "5"


@pytest.mark.parametrize(
    "body",
    [
        {"format": "pdf"},
        {"format": "csv", "from": "2026-11-01T00:00:00"},
        {"format": "csv", "from": "2026-11-02T00:00:00Z", "to": "2026-11-01T00:00:00Z"},
        {"format": "csv", "actor": "user admin"},
        {"format": "csv", "limit": 5},
        {},
    ],
    ids=["unknown-format", "no-timezone", "reversed", "invalid-actor", "unknown-field", "no-format"],
)
def test_an_invalid_request_is_refused_and_nothing_is_exported(client, sign_in_as, migrated_engine, body):
    sign_in_as("user_admin")

    response = client.post("/audit/events/export", json=body)

    assert response.status_code == 422
    assert exports(migrated_engine) == []


def test_after_ten_reports_in_an_hour_the_next_is_refused(client, sign_in_as, migrated_engine):
    limiter = SlidingWindowLimiter(10, 3600)
    app.dependency_overrides[get_export_limiter] = lambda: limiter
    sign_in_as("user_admin")

    assert all(export(client).status_code == 200 for _ in range(10))
    refused = export(client)

    assert refused.status_code == 429
    assert refused.json() == {"detail": "Report limit reached. Try again later."}
    assert int(refused.headers["Retry-After"]) > 0
    assert len(exports(migrated_engine)) == 10


def test_the_production_limit_is_ten_reports_an_hour():
    from app.audit.infrastructure.dependencies import EXPORTS_PER_HOUR

    assert EXPORTS_PER_HOUR == 10


def test_without_a_session_nothing_is_exported(client, migrated_engine, monkeypatch):
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "http://localhost:5173")

    assert export(client).status_code == 401
    assert exports(migrated_engine) == []
