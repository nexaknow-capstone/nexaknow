import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.identity.adapters.inbound.authentication import get_authenticated_user_id
from app.identity.adapters.outbound.persistence.models import UserRecord
from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.domain.users import Role, User
from app.main import app


# in-memory stand-in for the UserRepository port: same get/save methods,
# backed by a dictionary instead of PostgreSQL; counts saves so tests can
# check whether anything was written
class FakeUserRepository:
    def __init__(self, *users: User):
        self._users = {user.id: user for user in users}
        self.save_count = 0

    def get(self, user_id: str) -> User | None:
        return self._users.get(user_id)

    def save(self, user: User) -> None:
        self._users[user.id] = user
        self.save_count += 1


@pytest.fixture
def fake_users():
    return FakeUserRepository


# users seeded for API tests; ids use Clerk's user id format, since
# users.id stores the Clerk user id
SEEDED_USERS = (
    User(id="user_admin", role=Role.SUPER_ADMIN, department="it"),
    User(id="user_manager", role=Role.MANAGER, department="finance"),
    User(id="user_employee", role=Role.EMPLOYEE, department="finance"),
    User(id="user_other", role=Role.EMPLOYEE, department="hr"),
)


# seeds the migrated test database, runs the real app against it, and
# afterwards removes all users, audit events and authentication overrides
@pytest.fixture
def client(migrated_engine, monkeypatch):
    with Session(migrated_engine) as session:
        repository = SqlAlchemyUserRepository(session)
        for user in SEEDED_USERS:
            repository.save(user)
        session.commit()

    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    with Session(migrated_engine) as session:
        session.execute(delete(AuditEventRecord))
        session.execute(delete(UserRecord))
        session.commit()


# replaces Clerk verification at the authentication boundary only;
# everything after it (repository, use case, domain rule) is real
@pytest.fixture
def sign_in_as():
    def sign_in(user_id: str) -> None:
        app.dependency_overrides[get_authenticated_user_id] = lambda: user_id

    return sign_in
