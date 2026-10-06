from app.identity.domain.users import Role, User, can_manage_user


def make_user(role: Role, department: str = "finance") -> User:
    return User(id=f"{role.value}-{department}", role=role, department=department)


def test_super_admin_can_manage_any_user():
    admin = make_user(Role.SUPER_ADMIN, "it")

    assert can_manage_user(admin, make_user(Role.MANAGER, "hr"))


def test_manager_can_manage_employee_in_own_department():
    manager = make_user(Role.MANAGER, "finance")

    assert can_manage_user(manager, make_user(Role.EMPLOYEE, "finance"))


def test_manager_cannot_manage_employee_in_another_department():
    manager = make_user(Role.MANAGER, "finance")

    assert not can_manage_user(manager, make_user(Role.EMPLOYEE, "hr"))


def test_manager_cannot_manage_another_manager():
    manager = make_user(Role.MANAGER, "finance")

    assert not can_manage_user(manager, make_user(Role.MANAGER, "finance"))


def test_manager_cannot_manage_super_admin():
    manager = make_user(Role.MANAGER, "finance")

    assert not can_manage_user(manager, make_user(Role.SUPER_ADMIN, "finance"))


def test_employee_cannot_manage_users():
    employee = make_user(Role.EMPLOYEE, "finance")

    assert not can_manage_user(employee, make_user(Role.EMPLOYEE, "finance"))
