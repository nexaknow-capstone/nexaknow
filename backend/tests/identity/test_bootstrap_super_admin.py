import pytest
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.identity.adapters.outbound.persistence.models import UserRecord
from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.application.provision_user import UserAlreadyProvisioned
from app.identity.domain.users import Role, User
from app.identity.infrastructure.bootstrap_super_admin import bootstrap_super_admin
from app.shared.infrastructure.database import create_session_factory


# real PostgreSQL: the command commits, so each test cleans the table
@pytest.fixture
def session_factory(migrated_engine):
    yield create_session_factory(migrated_engine)
    with Session(migrated_engine) as session:
        session.execute(delete(UserRecord))
        session.commit()


def stored_user(session_factory, user_id: str) -> User | None:
    with session_factory() as session:
        return SqlAlchemyUserRepository(session).get(user_id)


def test_bootstrap_commits_the_first_super_admin(session_factory):
    bootstrap_super_admin(session_factory, "user_admin", "it")

    assert stored_user(session_factory, "user_admin") == User(
        id="user_admin", role=Role.SUPER_ADMIN, department="it"
    )


def test_running_bootstrap_twice_is_safe(session_factory):
    bootstrap_super_admin(session_factory, "user_admin", "it")
    bootstrap_super_admin(session_factory, "user_admin", "it")

    assert stored_user(session_factory, "user_admin").role is Role.SUPER_ADMIN


def test_bootstrap_does_not_promote_an_existing_user(session_factory):
    with session_factory() as session:
        SqlAlchemyUserRepository(session).save(
            User(id="user_manager", role=Role.MANAGER, department="finance")
        )
        session.commit()

    with pytest.raises(UserAlreadyProvisioned):
        bootstrap_super_admin(session_factory, "user_manager", "finance")

    assert stored_user(session_factory, "user_manager").role is Role.MANAGER
