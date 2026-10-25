from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.audit_log import SqlAlchemyAuditLog
from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.audit.domain.events import AuditEvent, AuditOutcome
from app.identity.adapters.outbound.persistence.models import UserRecord
from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.correct_user_id import UserIdTaken
from app.identity.domain.users import Role, User
from app.identity.infrastructure.correct_user_id import main, run_correction
from app.shared.infrastructure.database import create_session_factory

# real PostgreSQL (nexaknow_test via migrated_engine). The command commits,
# so each test empties users and audit_events afterwards. main() is only
# called with arguments it rejects before connecting: it would otherwise
# use DATABASE_URL, the development database

ADMIN = User(id="user_admin", role=Role.SUPER_ADMIN, department="it", job_title="CEO")
BROKEN = User(id=" user_2Fahim", role=Role.MANAGER, department="finance", job_title="Lead")
OTHER = User(id="user_2Prashanna", role=Role.EMPLOYEE, department="finance")
NEW_ID = "user_2Fahim"
# the provisioning event recorded when the broken id was stored
HISTORY = AuditEvent(
    uuid4(), datetime(2026, 10, 24, 4, 39, tzinfo=UTC), "user_admin", "user.provision",
    AuditOutcome.SUCCESS, BROKEN.id,
)


@pytest.fixture
def session_factory(migrated_engine):
    factory = create_session_factory(migrated_engine)
    with factory() as session:
        repository = SqlAlchemyUserRepository(session)
        for user in (ADMIN, BROKEN, OTHER):
            repository.save(user)
        SqlAlchemyAuditLog(session).record(HISTORY)
        session.commit()
    yield factory
    with Session(migrated_engine) as session:
        session.execute(delete(AuditEventRecord))
        session.execute(delete(UserRecord))
        session.commit()


def users(factory) -> dict[str, User]:
    with factory() as session:
        rows = session.scalars(select(UserRecord)).all()
        return {r.id: SqlAlchemyUserRepository(session).get(r.id) for r in rows}


def events(factory) -> list[tuple]:
    with factory() as session:
        rows = session.scalars(select(AuditEventRecord).order_by(AuditEventRecord.occurred_at))
        return [(r.id, r.actor_id, r.action, r.outcome, r.target_id) for r in rows]


def run(factory, *, apply, actor="user_admin", new=NEW_ID, audit_log=SqlAlchemyAuditLog):
    return run_correction(
        factory, actor, BROKEN.id, new, Role.MANAGER, "finance", apply, audit_log
    )


def test_dry_run_checks_everything_and_writes_nothing(session_factory):
    before_users, before_events = users(session_factory), events(session_factory)

    result = run(session_factory, apply=False)

    assert result.id == NEW_ID
    assert users(session_factory) == before_users
    assert events(session_factory) == before_events


def test_apply_corrects_the_id_in_place_and_keeps_history(session_factory):
    run(session_factory, apply=True)

    stored = users(session_factory)
    assert set(stored) == {"user_admin", NEW_ID, OTHER.id}
    assert stored[NEW_ID] == User(
        id=NEW_ID, role=Role.MANAGER, department="finance", job_title="Lead"
    )
    assert stored["user_admin"] == ADMIN and stored[OTHER.id] == OTHER
    trail = events(session_factory)
    # the earlier event is untouched, still pointing at the id it recorded
    assert trail[0] == (HISTORY.id, "user_admin", "user.provision", "success", BROKEN.id)
    assert [e[1:] for e in trail[1:]] == [
        ("user_admin", "user.id_correction_from", "success", BROKEN.id),
        ("user_admin", "user.id_correction_to", "success", NEW_ID),
    ]


def test_new_id_already_taken_is_refused_without_changes(session_factory):
    with pytest.raises(UserIdTaken):
        run(session_factory, apply=True, new=OTHER.id)

    assert BROKEN.id in users(session_factory)
    assert len(events(session_factory)) == 1


def test_refused_actor_commits_only_the_denial(session_factory):
    with pytest.raises(UserManagementDenied):
        run(session_factory, apply=True, actor=OTHER.id)

    assert BROKEN.id in users(session_factory)
    assert [e[1:] for e in events(session_factory)[1:]] == [
        (OTHER.id, "user.id_correction_from", "denied", BROKEN.id)
    ]


# the second audit write fails after the id change has reached PostgreSQL:
# nothing is committed, so the id, the first event and the history stay
class FailingSecondEvent:
    def __init__(self, session):
        self._log = SqlAlchemyAuditLog(session)
        self._session = session
        self._calls = 0

    def record(self, event):
        self._calls += 1
        if self._calls == 2:
            self._session.flush()
            raise RuntimeError("audit storage unavailable")
        self._log.record(event)


def test_audit_failure_rolls_back_the_whole_correction(session_factory):
    with pytest.raises(RuntimeError):
        run(session_factory, apply=True, audit_log=FailingSecondEvent)

    stored = users(session_factory)
    assert BROKEN.id in stored and NEW_ID not in stored
    assert len(events(session_factory)) == 1


# the database itself refuses a duplicate id, even if the use case's check
# were bypassed (for example, a user created at the same moment)
def test_repository_change_id_cannot_create_a_duplicate(session_factory):
    with session_factory() as session:
        with pytest.raises(IntegrityError):
            SqlAlchemyUserRepository(session).change_id(BROKEN.id, OTHER.id)

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(UserRecord)) == 3


@pytest.mark.parametrize("old_json", ["user_2Fahim", "5", "[\"x\"]", "{not json"])
def test_old_id_must_be_a_json_string(old_json, capsys):
    code = main([
        "--actor", "user_admin", "--old-json", old_json, "--new", NEW_ID,
        "--expect-role", "manager", "--expect-department", "finance",
    ])

    assert code == 2
    assert "--old-json must be a JSON string" in capsys.readouterr().out
