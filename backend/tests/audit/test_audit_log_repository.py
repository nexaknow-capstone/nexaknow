import pytest
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.audit_log import SqlAlchemyAuditLog
from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.audit.application.record_event import record_event
from app.audit.domain.events import AuditOutcome
from app.identity.adapters.outbound.persistence.models import UserRecord
from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.domain.users import Role, User

NEW_USER = User(id="user_new", role=Role.EMPLOYEE, department="finance")


# these tests commit real transactions, so each one empties both tables
@pytest.fixture
def engine(migrated_engine):
    yield migrated_engine
    with Session(migrated_engine) as session:
        session.execute(delete(AuditEventRecord))
        session.execute(delete(UserRecord))
        session.commit()


def stored_events(engine) -> list[AuditEventRecord]:
    with Session(engine) as session:
        return list(session.scalars(select(AuditEventRecord)))


def test_recorded_event_is_stored_with_its_details(engine):
    with Session(engine) as session:
        event = record_event(
            SqlAlchemyAuditLog(session),
            "user_admin",
            "user.provisioned",
            AuditOutcome.SUCCESS,
            "user_new",
        )
        session.commit()

    [stored] = stored_events(engine)
    assert stored.id == event.id
    assert stored.occurred_at == event.occurred_at
    assert (stored.actor_id, stored.action, stored.outcome, stored.target_id) == (
        "user_admin",
        "user.provisioned",
        "success",
        "user_new",
    )


# proves the design for provisioning: the user change and its audit event
# share one session, so they are committed or rolled back together
def test_user_change_and_audit_event_commit_together(engine):
    with Session(engine) as session:
        SqlAlchemyUserRepository(session).save(NEW_USER)
        record_event(SqlAlchemyAuditLog(session), "user_admin", "user.provisioned",
                     AuditOutcome.SUCCESS, NEW_USER.id)
        session.commit()

    with Session(engine) as session:
        assert SqlAlchemyUserRepository(session).get(NEW_USER.id) == NEW_USER
    assert len(stored_events(engine)) == 1


def test_user_change_and_audit_event_roll_back_together(engine):
    with Session(engine) as session:
        SqlAlchemyUserRepository(session).save(NEW_USER)
        record_event(SqlAlchemyAuditLog(session), "user_admin", "user.provisioned",
                     AuditOutcome.SUCCESS, NEW_USER.id)
        session.flush()  # both rows reach the database inside the transaction
        session.rollback()

    with Session(engine) as session:
        assert SqlAlchemyUserRepository(session).get(NEW_USER.id) is None
    assert stored_events(engine) == []
