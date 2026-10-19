from app.identity.application.user_department import get_user_department
from app.identity.domain.users import Role, User

EMPLOYEE = User(id="user_employee", role=Role.EMPLOYEE, department="finance")


def test_provisioned_user_department_is_a_plain_value(fake_users):
    assert get_user_department(fake_users(EMPLOYEE), "user_employee") == "finance"


# unknown users have no department, so scope checks against them fail closed
def test_unknown_user_has_no_department(fake_users):
    assert get_user_department(fake_users(EMPLOYEE), "user_unknown") is None
