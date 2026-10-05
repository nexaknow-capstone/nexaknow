import pytest
from sqlalchemy.orm import Session

from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.domain.users import Role, User


# each test runs inside a transaction that is rolled back, so no data
# leaks between tests (migrated_engine comes from tests/conftest.py)
@pytest.fixture
def session(migrated_engine):
    connection = migrated_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    transaction.rollback()
    connection.close()


def reload(session: Session, user_id: str) -> User | None:
    # forces a real database read instead of the session's in-memory copy
    session.flush()
    session.expunge_all()
    return SqlAlchemyUserRepository(session).get(user_id)


def test_saved_user_can_be_retrieved(session):
    user = User(id="user-1", role=Role.MANAGER, department="finance")

    SqlAlchemyUserRepository(session).save(user)

    assert reload(session, "user-1") == user


def test_role_and_department_are_mapped_back_to_the_domain(session):
    SqlAlchemyUserRepository(session).save(
        User(id="admin-1", role=Role.SUPER_ADMIN, department="it")
    )

    loaded = reload(session, "admin-1")

    assert loaded.role is Role.SUPER_ADMIN
    assert loaded.department == "it"


def test_saving_an_existing_user_updates_it(session):
    repository = SqlAlchemyUserRepository(session)
    repository.save(User(id="user-2", role=Role.EMPLOYEE, department="hr"))
    reload(session, "user-2")

    repository.save(User(id="user-2", role=Role.MANAGER, department="hr"))

    assert reload(session, "user-2").role is Role.MANAGER


def test_unknown_user_returns_none(session):
    assert SqlAlchemyUserRepository(session).get("missing") is None
