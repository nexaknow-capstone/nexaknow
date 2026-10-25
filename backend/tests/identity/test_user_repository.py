import pytest
from sqlalchemy.orm import Session

from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.application.load_user_for_management import UserNotFound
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


# change_id updates the primary key of the existing row: no second user,
# and every other field is kept
def test_change_id_updates_the_existing_row(session):
    repository = SqlAlchemyUserRepository(session)
    repository.save(User(id=" user_2Old", role=Role.MANAGER, department="finance", job_title="Lead"))
    reload(session, " user_2Old")

    repository.change_id(" user_2Old", "user_2Old")

    assert reload(session, "user_2Old") == User(
        id="user_2Old", role=Role.MANAGER, department="finance", job_title="Lead"
    )
    assert reload(session, " user_2Old") is None


def test_change_id_of_an_unknown_user_is_refused(session):
    with pytest.raises(UserNotFound):
        SqlAlchemyUserRepository(session).change_id("user_unknown", "user_2New")


def test_list_all_returns_every_user_in_a_stable_order(session):
    repository = SqlAlchemyUserRepository(session)
    for user in (
        User(id="user_b", role=Role.EMPLOYEE, department="hr"),
        User(id="user_a", role=Role.SUPER_ADMIN, department="it"),
        User(id="user_c", role=Role.EMPLOYEE, department="finance"),
    ):
        repository.save(user)
    session.flush()

    assert [u.id for u in repository.list_all()] == ["user_c", "user_b", "user_a"]


def test_count_super_admins_for_update_counts_only_super_admins(session):
    repository = SqlAlchemyUserRepository(session)
    repository.save(User(id="user_a", role=Role.SUPER_ADMIN, department="it"))
    repository.save(User(id="user_b", role=Role.SUPER_ADMIN, department="it"))
    repository.save(User(id="user_c", role=Role.MANAGER, department="it"))
    session.flush()

    assert repository.count_super_admins_for_update() == 2
