import pytest

from app.identity.domain.users import User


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
