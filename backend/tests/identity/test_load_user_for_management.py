import pytest

from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.load_user_for_management import (
    UserNotFound,
    load_user_for_management,
)
from app.identity.domain.users import Role, User

MANAGER = User(id="manager-1", role=Role.MANAGER, department="finance")
EMPLOYEE = User(id="employee-1", role=Role.EMPLOYEE, department="finance")
OTHER_EMPLOYEE = User(id="employee-2", role=Role.EMPLOYEE, department="hr")


def test_manager_loads_employee_in_own_department(fake_users):
    users = fake_users(MANAGER, EMPLOYEE)

    assert load_user_for_management(users, "manager-1", "employee-1") == EMPLOYEE


def test_manager_is_denied_employee_in_another_department(fake_users):
    users = fake_users(MANAGER, OTHER_EMPLOYEE)

    with pytest.raises(UserManagementDenied):
        load_user_for_management(users, "manager-1", "employee-2")


def test_unknown_target_is_reported(fake_users):
    users = fake_users(MANAGER)

    with pytest.raises(UserNotFound) as error:
        load_user_for_management(users, "manager-1", "missing")

    assert error.value.user_id == "missing"


def test_actor_without_identity_record_is_denied(fake_users):
    users = fake_users(EMPLOYEE)

    with pytest.raises(UserManagementDenied) as denied:
        load_user_for_management(users, "unregistered", "employee-1")

    assert denied.value.actor_id == "unregistered"
