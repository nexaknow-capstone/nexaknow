from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.audit_log import SqlAlchemyAuditLog
from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.audit.domain.events import AuditEvent, AuditOutcome
from app.main import app

# fixtures client and sign_in_as come from tests/conftest.py: the real app on
# the test PostgreSQL with only Clerk verification replaced. Seeded users:
# user_admin (Super Admin), user_manager (Manager), user_employee and
# user_other (Employees)

START = datetime(2026, 10, 22, 9, 0, tzinfo=UTC)
FIELDS = {"id", "occurred_at", "actor_id", "action", "outcome", "target_id", "department"}


def seed(engine, *events):
    with Session(engine) as session:
        log = SqlAlchemyAuditLog(session)
        for e in events:
            log.record(e)
        session.commit()


def event(minute, action="document.upload", outcome=AuditOutcome.SUCCESS, target="doc-1", actor="user_manager"):
    return AuditEvent(
        uuid4(), START + timedelta(minutes=minute), actor, action, outcome, target
    )


# an event as stored before departments were recorded (migration 0009)
def seed_historical(engine, minute, actor="user_manager"):
    with Session(engine) as session:
        record = AuditEventRecord(
            id=uuid4(), occurred_at=START + timedelta(minutes=minute), actor_id=actor,
            action="document.upload", outcome="success", target_id=None, department=None,
        )
        session.add(record)
        session.commit()
        return record.id


def stored(engine):
    with Session(engine) as session:
        rows = session.scalars(select(AuditEventRecord)).all()
        return sorted((r.actor_id, r.action, r.outcome, r.target_id) for r in rows)


def test_openapi_documents_the_endpoint():
    operation = app.openapi()["paths"]["/audit/events"]["get"]

    assert {"200", "403", "422"} <= set(operation["responses"])
    assert {p["name"] for p in operation["parameters"]} == {
        "action", "outcome", "actor", "department", "from", "to", "limit",
    }
    assert operation["security"] == [{"HTTPBearer": []}]


def test_super_admin_reads_real_events_newest_first(client, sign_in_as, migrated_engine):
    older = event(1)
    newer = event(2, "document.approve", AuditOutcome.DENIED, None)
    seed(migrated_engine, older, newer)
    sign_in_as("user_admin")

    response = client.get("/audit/events")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    body = response.json()
    assert [e["id"] for e in body] == [str(newer.id), str(older.id)]
    assert all(set(e) == FIELDS for e in body)
    assert body[0] == {
        "id": str(newer.id),
        "occurred_at": "2026-10-22T09:02:00Z",
        "actor_id": "user_manager",
        "action": "document.approve",
        "outcome": "denied",
        "target_id": None,
        # the seeded Manager's department when the event was recorded
        "department": "finance",
    }


# a successful read changes nothing, not even the audit trail
def test_a_successful_read_records_nothing(client, sign_in_as, migrated_engine):
    seed(migrated_engine, event(1))
    sign_in_as("user_admin")

    client.get("/audit/events")

    assert stored(migrated_engine) == [("user_manager", "document.upload", "success", "doc-1")]


# events written by real requests appear as they were stored
def test_events_from_real_actions_are_listed(client, sign_in_as):
    sign_in_as("user_admin")
    client.put("/identity/users/user_manager/job-title", json={"job_title": "Finance Lead"})

    [listed] = client.get("/audit/events").json()

    assert (listed["actor_id"], listed["action"], listed["outcome"], listed["target_id"]) == (
        "user_admin", "user.job_title_change", "success", "user_manager"
    )
    # the actor's department, not the target's
    assert listed["department"] == "it"


def test_filters_by_action_and_outcome(client, sign_in_as, migrated_engine):
    approve = event(1, "document.approve")
    denied = event(2, "document.approve", AuditOutcome.DENIED)
    upload = event(3, "document.upload", AuditOutcome.DENIED)
    seed(migrated_engine, approve, denied, upload)
    sign_in_as("user_admin")

    def ids(**params):
        return [e["id"] for e in client.get("/audit/events", params=params).json()]

    assert ids(action="document.approve") == [str(denied.id), str(approve.id)]
    assert ids(outcome="denied") == [str(upload.id), str(denied.id)]
    assert ids(action="document.approve", outcome="success") == [str(approve.id)]


# docs/decisions/0035: actor, department and a period, all in the query


def ids_for(client, **params):
    response = client.get("/audit/events", params=params)
    assert response.status_code == 200, response.text
    return [e["id"] for e in response.json()]


def test_filters_by_actor_department_and_period(client, sign_in_as, migrated_engine):
    manager = event(1)
    admin = event(2, actor="user_admin")
    other = event(3, actor="user_other")
    seed(migrated_engine, manager, admin, other)
    sign_in_as("user_admin")

    assert ids_for(client, actor="user_admin") == [str(admin.id)]
    assert ids_for(client, department="finance") == [str(manager.id)]
    assert ids_for(client, department="hr") == [str(other.id)]
    assert ids_for(client, **{"from": "2026-10-22T09:02:00Z", "to": "2026-10-22T09:03:00Z"}) == [str(admin.id)]
    assert ids_for(client, **{"from": "2026-10-22T09:02:00Z"}) == [str(other.id), str(admin.id)]
    assert ids_for(client, to="2026-10-22T09:02:00Z") == [str(manager.id)]


# a period written in any timezone is the same instant: 20:02 in Sydney
# (UTC+11) is 09:02 UTC
def test_the_period_is_compared_as_an_instant(client, sign_in_as, migrated_engine):
    early, late = event(1), event(2)
    seed(migrated_engine, early, late)
    sign_in_as("user_admin")

    assert ids_for(client, **{"from": "2026-10-22T20:02:00+11:00"}) == [str(late.id)]


def test_every_filter_combines(client, sign_in_as, migrated_engine):
    wanted = event(5, "document.approve", AuditOutcome.DENIED)
    seed(
        migrated_engine,
        wanted,
        event(6, "document.approve", AuditOutcome.DENIED, actor="user_admin"),
        event(7, "document.approve", AuditOutcome.SUCCESS),
        event(8, "document.upload", AuditOutcome.DENIED),
        event(90, "document.approve", AuditOutcome.DENIED),
    )
    sign_in_as("user_admin")

    assert ids_for(
        client, action="document.approve", outcome="denied", actor="user_manager",
        department="finance", **{"from": "2026-10-22T09:00:00Z", "to": "2026-10-22T10:00:00Z"},
    ) == [str(wanted.id)]


# events from before departments were recorded keep null: they are listed
# and found by actor, but never by department, and none is invented
def test_historical_events_have_no_department_and_never_match_one(client, sign_in_as, migrated_engine):
    historical = seed_historical(migrated_engine, 1)
    recorded = event(2)
    seed(migrated_engine, recorded)
    sign_in_as("user_admin")

    listed = {e["id"]: e["department"] for e in client.get("/audit/events").json()}

    assert listed == {str(historical): None, str(recorded.id): "finance"}
    assert ids_for(client, department="finance") == [str(recorded.id)]
    assert ids_for(client, actor="user_manager") == [str(recorded.id), str(historical)]


def test_an_actor_without_an_account_records_no_department(client, sign_in_as, migrated_engine):
    sign_in_as("user_not_in_database")
    client.get("/audit/events")
    sign_in_as("user_admin")

    [denial] = client.get("/audit/events", params={"actor": "user_not_in_database"}).json()

    assert (denial["action"], denial["outcome"], denial["department"]) == ("audit.read", "denied", None)


@pytest.mark.parametrize(
    ("params", "detail"),
    [
        ({"from": "2026-11-01T00:00:00"}, "from and to need a timezone"),
        ({"to": "2026-11-01T00:00:00"}, "from and to need a timezone"),
        ({"from": "2026-11-02T00:00:00Z", "to": "2026-11-01T00:00:00Z"}, "from must be before to"),
        ({"from": "2026-11-01T00:00:00Z", "to": "2026-11-01T00:00:00Z"}, "from must be before to"),
    ],
    ids=["naive-from", "naive-to", "reversed", "empty"],
)
def test_an_invalid_period_is_refused(client, sign_in_as, migrated_engine, params, detail):
    sign_in_as("user_admin")

    response = client.get("/audit/events", params=params)

    assert response.status_code == 422
    assert response.json() == {"detail": detail}
    assert stored(migrated_engine) == []


# the role is checked before the period: a refused caller is audited
def test_a_refused_caller_is_audited_even_with_an_invalid_period(client, sign_in_as, migrated_engine):
    sign_in_as("user_manager")

    response = client.get(
        "/audit/events", params={"from": "2026-11-02T00:00:00Z", "to": "2026-11-01T00:00:00Z"},
    )

    assert response.status_code == 403
    assert stored(migrated_engine) == [("user_manager", "audit.read", "denied", None)]


def test_at_most_200_events_by_default_and_fewer_on_request(client, sign_in_as, migrated_engine):
    seed(migrated_engine, *[event(minute) for minute in range(205)])
    sign_in_as("user_admin")

    assert len(client.get("/audit/events").json()) == 200
    latest = client.get("/audit/events", params={"limit": 3}).json()
    assert [e["occurred_at"] for e in latest] == [
        "2026-10-22T12:24:00Z", "2026-10-22T12:23:00Z", "2026-10-22T12:22:00Z"
    ]


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 201},
        {"limit": 0},
        {"outcome": "maybe"},
        {"action": "Document.Approve"},
        {"action": "document approve"},
        {"action": "a" * 65},
        {"actor": "user admin"},
        {"actor": "a" * 256},
        {"department": " finance"},
        {"department": "fin\x01ance"},
        {"department": "f" * 256},
        {"from": "yesterday"},
    ],
)
def test_invalid_filters_are_rejected(client, sign_in_as, params):
    sign_in_as("user_admin")

    assert client.get("/audit/events", params=params).status_code == 422


@pytest.mark.parametrize("caller", ["user_manager", "user_employee"])
def test_others_are_refused_and_the_attempt_is_audited(client, sign_in_as, migrated_engine, caller):
    seed(migrated_engine, event(1))
    sign_in_as(caller)

    response = client.get("/audit/events")

    assert response.status_code == 403
    assert response.json() == {"detail": "Audit access not allowed"}
    assert response.headers["Cache-Control"] == "no-store"
    assert (caller, "audit.read", "denied", None) in stored(migrated_engine)


# a verified Clerk user without a NexaKnow account is refused too, and the
# attempt is recorded under their Clerk id
def test_unprovisioned_caller_is_refused_and_audited(client, sign_in_as, migrated_engine):
    sign_in_as("user_not_in_database")

    response = client.get("/audit/events")

    assert response.status_code == 403
    assert stored(migrated_engine) == [("user_not_in_database", "audit.read", "denied", None)]


# job titles are display data; authorization reads the role
def test_a_job_title_grants_nothing(client, sign_in_as):
    sign_in_as("user_admin")
    client.put("/identity/users/user_employee/job-title", json={"job_title": "CEO"})
    sign_in_as("user_employee")

    assert client.get("/audit/events").status_code == 403


def test_request_without_clerk_token_is_rejected(client, migrated_engine, monkeypatch):
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "http://localhost:5173")

    assert client.get("/audit/events").status_code == 401
    assert stored(migrated_engine) == []
