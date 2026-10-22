from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.audit_log import SqlAlchemyAuditLog
from app.audit.adapters.outbound.persistence.audit_trail import SqlAlchemyAuditTrail
from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.audit.domain.events import AuditEvent, AuditOutcome

# real PostgreSQL (nexaknow_test); migrated_engine comes from tests/conftest.py

START = datetime(2026, 10, 22, 9, 0, tzinfo=UTC)


# each test runs inside a transaction that is rolled back afterwards
@pytest.fixture
def session(migrated_engine):
    connection = migrated_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    transaction.rollback()
    connection.close()


def event(minute, action="document.upload", outcome=AuditOutcome.SUCCESS, target="doc"):
    return AuditEvent(
        uuid4(), START + timedelta(minutes=minute), "user_admin", action, outcome, target
    )


def store(session, *events):
    log = SqlAlchemyAuditLog(session)
    for e in events:
        log.record(e)
    session.flush()
    session.expunge_all()


def test_events_come_back_newest_first_with_every_stored_field(session):
    older, newer = event(1), event(2, "user.provision", AuditOutcome.DENIED, None)
    store(session, older, newer)

    assert SqlAlchemyAuditTrail(session).list_recent(None, None, 200) == [newer, older]


def test_events_in_the_same_instant_have_a_stable_order(session):
    same = [event(1) for _ in range(5)]
    store(session, *same)

    first = SqlAlchemyAuditTrail(session).list_recent(None, None, 200)
    second = SqlAlchemyAuditTrail(session).list_recent(None, None, 200)

    assert first == second == sorted(same, key=lambda e: e.id, reverse=True)


def test_action_and_outcome_filters_combine(session):
    approve = event(1, "document.approve")
    denied = event(2, "document.approve", AuditOutcome.DENIED)
    upload = event(3, "document.upload", AuditOutcome.DENIED)
    store(session, approve, denied, upload)
    trail = SqlAlchemyAuditTrail(session)

    assert trail.list_recent("document.approve", None, 200) == [denied, approve]
    assert trail.list_recent(None, AuditOutcome.DENIED, 200) == [upload, denied]
    assert trail.list_recent("document.approve", AuditOutcome.DENIED, 200) == [denied]
    assert trail.list_recent("document.reject", None, 200) == []


def test_limit_keeps_the_newest(session):
    events = [event(minute) for minute in range(5)]
    store(session, *events)

    assert SqlAlchemyAuditTrail(session).list_recent(None, None, 2) == [events[4], events[3]]


# a stored outcome the domain does not know is refused, not passed on
def test_a_corrupted_row_is_never_returned_as_evidence(session):
    session.add(AuditEventRecord(
        id=uuid4(), occurred_at=START, actor_id="user_admin", action="x.y",
        outcome="maybe", target_id=None,
    ))
    session.flush()

    with pytest.raises(ValueError):
        SqlAlchemyAuditTrail(session).list_recent(None, None, 200)
