import pytest

from app.identity.application.get_current_user import (
    UserNotProvisioned,
    get_current_user,
)
from app.identity.domain.users import Role, User

EMPLOYEE = User(id="user_employee", role=Role.EMPLOYEE, department="finance")
MANAGER = User(id="user_manager", role=Role.MANAGER, department="finance")


def test_provisioned_user_gets_their_own_record(fake_users):
    users = fake_users(EMPLOYEE, MANAGER)

    assert get_current_user(users, "user_employee") == EMPLOYEE


def test_unprovisioned_user_is_reported(fake_users):
    users = fake_users(EMPLOYEE)

    with pytest.raises(UserNotProvisioned) as error:
        get_current_user(users, "user_unknown")

    assert error.value.user_id == "user_unknown"
