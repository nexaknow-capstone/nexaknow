import pytest

from app.identity.application.authorize_user_management import (
    UserManagementDenied,
    authorize_user_management,
)
from app.identity.domain.users import Role, User


def test_allowed_actor_passes_without_error():
    manager = User(id="manager-1", role=Role.MANAGER, department="finance")
    employee = User(id="employee-1", role=Role.EMPLOYEE, department="finance")

    authorize_user_management(manager, employee)


def test_denied_actor_raises_with_both_user_ids():
    manager = User(id="manager-1", role=Role.MANAGER, department="finance")
    employee = User(id="employee-2", role=Role.EMPLOYEE, department="hr")

    with pytest.raises(UserManagementDenied) as denied:
        authorize_user_management(manager, employee)

    assert denied.value.actor_id == "manager-1"
    assert denied.value.target_id == "employee-2"


def test_employee_is_denied():
    employee = User(id="employee-1", role=Role.EMPLOYEE, department="finance")
    colleague = User(id="employee-3", role=Role.EMPLOYEE, department="finance")

    with pytest.raises(UserManagementDenied):
        authorize_user_management(employee, colleague)
