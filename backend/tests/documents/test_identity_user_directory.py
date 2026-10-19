from app.documents.adapters.outbound.directory.identity_user_directory import (
    IdentityUserDirectory,
)
from app.identity.domain.users import Role, User

EMPLOYEE = User(id="user_employee", role=Role.EMPLOYEE, department="finance")


# fake_users comes from tests/identity/conftest.py, so it is rebuilt here
class Users:
    def __init__(self, *users):
        self._users = {user.id: user for user in users}

    def get(self, user_id):
        return self._users.get(user_id)


def test_directory_answers_with_identity_department():
    directory = IdentityUserDirectory(Users(EMPLOYEE))

    assert directory.department_of("user_employee") == "finance"
    assert directory.department_of("user_unknown") is None
