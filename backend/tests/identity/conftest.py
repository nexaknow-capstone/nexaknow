from dataclasses import replace

import pytest

from app.identity.application.load_user_for_management import UserNotFound
from app.identity.domain.users import Role, User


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

    def change_id(self, old_id: str, new_id: str) -> None:
        if old_id not in self._users:
            raise UserNotFound(old_id)
        if new_id in self._users:
            raise ValueError("duplicate id")
        self._users[new_id] = replace(self._users.pop(old_id), id=new_id)

    def list_all(self) -> list[User]:
        return sorted(self._users.values(), key=lambda u: (u.role.value, u.department, u.id))

    def count_super_admins_for_update(self) -> int:
        return sum(1 for user in self._users.values() if user.role is Role.SUPER_ADMIN)


@pytest.fixture
def fake_users():
    return FakeUserRepository
