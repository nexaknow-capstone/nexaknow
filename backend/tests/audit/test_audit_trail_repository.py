from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.audit_log import SqlAlchemyAuditLog
from app.audit.adapters.outbound.persistence.audit_trail import SqlAlchemyAuditTrail
from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.audit.application.ports import AuditFilter
from app.audit.domain.events import AuditEvent, AuditOutcome

# real PostgreSQL (nexaknow_test); migrated_engine comes from tests/conftest.py

START = datetime(2026, 10, 22, 9, 0, tzinfo=UTC)
EVERYTHING = AuditFilter()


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


# the actors' departments when the events are recorded, as Identity would
# give them; anyone else has no account
class Departments:
    def __init__(self, departments: dict[str, str]):
        self.departments = departments

    def department_of(self, actor_id):
        return self.departments.get(actor_id)


DEPARTMENTS = Departments({"user_admin": "it", "user_manager": "finance", "user_hr": "hr"})


def event(minute, action="document.upload", outcome=AuditOutcome.SUCCESS, target="doc", actor="user_admin"):
    return AuditEvent(
        uuid4(), START + timedelta(minutes=minute), actor, action, outcome, target
    )


# records the events as the application does, and returns them as stored:
# with the actor's department at that moment
def store(session, *events, departments=DEPARTMENTS):
    log = SqlAlchemyAuditLog(session, departments)
    for e in events:
        log.record(e)
    session.flush()
    session.expunge_all()
    return [replace(e, department=departments.department_of(e.actor_id)) for e in events]


def test_events_come_back_newest_first_with_every_stored_field(session):
    older, newer = store(session, event(1), event(2, "user.provision", AuditOutcome.DENIED, None))

    assert SqlAlchemyAuditTrail(session).list_recent(EVERYTHING, 200) == [newer, older]
    assert newer.department == "it"


def test_events_in_the_same_instant_have_a_stable_order(session):
    same = store(session, *[event(1) for _ in range(5)])

    first = SqlAlchemyAuditTrail(session).list_recent(EVERYTHING, 200)
    second = SqlAlchemyAuditTrail(session).list_recent(EVERYTHING, 200)

    assert first == second == sorted(same, key=lambda e: e.id, reverse=True)


def test_action_and_outcome_filters_combine(session):
    approve, denied, upload = store(
        session,
        event(1, "document.approve"),
        event(2, "document.approve", AuditOutcome.DENIED),
        event(3, "document.upload", AuditOutcome.DENIED),
    )
    trail = SqlAlchemyAuditTrail(session)

    assert trail.list_recent(AuditFilter(action="document.approve"), 200) == [denied, approve]
    assert trail.list_recent(AuditFilter(outcome=AuditOutcome.DENIED), 200) == [upload, denied]
    assert trail.list_recent(
        AuditFilter(action="document.approve", outcome=AuditOutcome.DENIED), 200
    ) == [denied]
    assert trail.list_recent(AuditFilter(action="document.reject"), 200) == []


def test_limit_keeps_the_newest(session):
    events = store(session, *[event(minute) for minute in range(5)])

    assert SqlAlchemyAuditTrail(session).list_recent(EVERYTHING, 2) == [events[4], events[3]]


# a stored outcome the domain does not know is refused, not passed on
def test_a_corrupted_row_is_never_returned_as_evidence(session):
    session.add(AuditEventRecord(
        id=uuid4(), occurred_at=START, actor_id="user_admin", action="x.y",
        outcome="maybe", target_id=None,
    ))
    session.flush()

    with pytest.raises(ValueError):
        SqlAlchemyAuditTrail(session).list_recent(EVERYTHING, 200)


# department capture (docs/decisions/0035)


def test_each_event_records_its_actors_department_at_that_moment(session):
    departments = Departments({"user_x": "finance"})
    first, = store(session, event(1, actor="user_x"), departments=departments)
    departments.departments["user_x"] = "hr"  # moved after the first event
    second, = store(session, event(2, actor="user_x"), departments=departments)

    stored = SqlAlchemyAuditTrail(session).list_recent(EVERYTHING, 200)

    assert [(e.id, e.department) for e in stored] == [(second.id, "hr"), (first.id, "finance")]


# an actor without an account, such as a system job or an unprovisioned
# caller, has no department: nothing is invented
@pytest.mark.parametrize("actor", ["system:retention", "user_unknown"])
def test_an_actor_without_an_account_records_no_department(session, actor):
    store(session, event(1, actor=actor))

    [stored] = SqlAlchemyAuditTrail(session).list_recent(EVERYTHING, 200)

    assert stored.department is None


# the default directory is Identity: the department comes from the users
# table in the same transaction
def test_by_default_the_department_comes_from_identity(session):
    from app.identity.adapters.outbound.persistence.user_repository import SqlAlchemyUserRepository
    from app.identity.domain.users import Role, User

    SqlAlchemyUserRepository(session).save(User(id="user_audit_probe", role=Role.EMPLOYEE, department="finance"))
    session.flush()
    SqlAlchemyAuditLog(session).record(event(1, actor="user_audit_probe"))
    session.flush()
    session.expunge_all()

    [stored] = SqlAlchemyAuditTrail(session).list_recent(AuditFilter(actor_id="user_audit_probe"), 200)

    assert stored.department == "finance"


# events recorded before departments were (migration 0009) keep NULL: they
# are listed as before and never match a department
def test_historical_events_without_a_department_never_match_one(session):
    session.add(AuditEventRecord(
        id=uuid4(), occurred_at=START, actor_id="user_admin", action="document.upload",
        outcome="success", target_id=None, department=None,
    ))
    session.flush()
    trail = SqlAlchemyAuditTrail(session)

    [historical] = trail.list_recent(EVERYTHING, 200)
    assert historical.department is None
    assert trail.list_recent(AuditFilter(department="it"), 200) == []
    assert trail.list_recent(AuditFilter(actor_id="user_admin"), 200) == [historical]


# actor, department and period


def test_actor_and_department_filters(session):
    admin, manager, hr = store(
        session, event(1), event(2, actor="user_manager"), event(3, actor="user_hr"),
    )
    trail = SqlAlchemyAuditTrail(session)

    assert trail.list_recent(AuditFilter(actor_id="user_manager"), 200) == [manager]
    assert trail.list_recent(AuditFilter(department="hr"), 200) == [hr]
    assert trail.list_recent(AuditFilter(department="it"), 200) == [admin]
    assert trail.list_recent(AuditFilter(department="sales"), 200) == []
    assert trail.list_recent(AuditFilter(actor_id="user_admin", department="hr"), 200) == []


# from is included, to is not, so consecutive periods never share an event
def test_the_period_includes_from_and_excludes_to(session):
    events = store(session, *[event(minute) for minute in range(5)])
    trail = SqlAlchemyAuditTrail(session)

    def period(start, end):
        return AuditFilter(
            occurred_from=None if start is None else START + timedelta(minutes=start),
            occurred_to=None if end is None else START + timedelta(minutes=end),
        )

    assert trail.list_recent(period(1, 3), 200) == [events[2], events[1]]
    assert trail.list_recent(period(3, None), 200) == [events[4], events[3]]
    assert trail.list_recent(period(None, 1), 200) == [events[0]]
    assert trail.list_recent(period(1, 2), 200) + trail.list_recent(period(2, 3), 200) == [
        events[1], events[2],
    ]


# the period is compared as an instant, whatever timezone it is written in
def test_the_period_compares_instants_across_timezones(session):
    at_nine_utc, = store(session, event(0))
    sydney = timezone(timedelta(hours=11))
    trail = SqlAlchemyAuditTrail(session)

    # 20:00 in Sydney (UTC+11) is 09:00 UTC
    assert trail.list_recent(AuditFilter(occurred_from=datetime(2026, 10, 22, 20, 0, tzinfo=sydney)), 200) == [
        at_nine_utc
    ]
    assert trail.list_recent(AuditFilter(occurred_to=datetime(2026, 10, 22, 20, 0, tzinfo=sydney)), 200) == []


def test_every_filter_combines_with_the_others(session):
    store(
        session,
        event(1, "document.approve", actor="user_manager"),
        event(2, "document.approve", AuditOutcome.DENIED, actor="user_admin"),
        event(3, "document.upload", AuditOutcome.DENIED, actor="user_manager"),
        event(30, "document.approve", AuditOutcome.DENIED, actor="user_manager"),
    )
    target = store(session, event(4, "document.approve", AuditOutcome.DENIED, actor="user_manager"))[0]

    found = SqlAlchemyAuditTrail(session).list_recent(AuditFilter(
        action="document.approve",
        outcome=AuditOutcome.DENIED,
        actor_id="user_manager",
        department="finance",
        occurred_from=START,
        occurred_to=START + timedelta(minutes=10),
    ), 200)

    assert found == [target]
