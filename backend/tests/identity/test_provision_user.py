import pytest

from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.provision_user import (
    UserAlreadyProvisioned,
    provision_initial_super_admin,
    provision_user,
)
from app.identity.domain.users import Role, User

SUPER_ADMIN = User(id="user_admin", role=Role.SUPER_ADMIN, department="it")
MANAGER = User(id="user_manager", role=Role.MANAGER, department="finance")


def audited(audit_log) -> list[tuple]:
    return [
        (e.actor_id, e.action, e.outcome.value, e.target_id) for e in audit_log.events
    ]


def test_super_admin_provisions_a_manager_and_it_is_audited(fake_users, fake_audit_log):
    users = fake_users(SUPER_ADMIN)

    result = provision_user(
        users, fake_audit_log, "user_admin", "user_new", Role.MANAGER, "hr"
    )

    assert result.created
    assert users.get("user_new") == User(id="user_new", role=Role.MANAGER, department="hr")
    assert audited(fake_audit_log) == [
        ("user_admin", "user.provision", "success", "user_new")
    ]


def test_manager_provisions_employee_in_own_department(fake_users, fake_audit_log):
    users = fake_users(MANAGER)

    provision_user(users, fake_audit_log, "user_manager", "user_new", Role.EMPLOYEE, "finance")

    assert users.get("user_new").role is Role.EMPLOYEE


@pytest.mark.parametrize(
    ("role", "department"),
    [(Role.EMPLOYEE, "hr"), (Role.MANAGER, "finance"), (Role.SUPER_ADMIN, "finance")],
)
def test_manager_out_of_scope_is_denied_and_audited(
    fake_users, fake_audit_log, role, department
):
    users = fake_users(MANAGER)

    with pytest.raises(UserManagementDenied):
        provision_user(users, fake_audit_log, "user_manager", "user_new", role, department)

    assert users.get("user_new") is None
    assert audited(fake_audit_log) == [
        ("user_manager", "user.provision", "denied", "user_new")
    ]


def test_unprovisioned_actor_is_denied_and_audited(fake_users, fake_audit_log):
    users = fake_users()

    with pytest.raises(UserManagementDenied):
        provision_user(users, fake_audit_log, "user_self", "user_self", Role.SUPER_ADMIN, "it")

    assert users.save_count == 0
    assert audited(fake_audit_log) == [
        ("user_self", "user.provision", "denied", "user_self")
    ]


def test_repeating_the_same_provisioning_changes_and_audits_nothing(
    fake_users, fake_audit_log
):
    existing = User(id="user_new", role=Role.MANAGER, department="hr")
    users = fake_users(SUPER_ADMIN, existing)

    result = provision_user(users, fake_audit_log, "user_admin", "user_new", Role.MANAGER, "hr")

    assert result.user == existing
    assert not result.created
    assert users.save_count == 0
    assert fake_audit_log.events == []


def test_existing_user_is_never_silently_changed(fake_users, fake_audit_log):
    existing = User(id="user_new", role=Role.EMPLOYEE, department="hr")
    users = fake_users(SUPER_ADMIN, existing)

    with pytest.raises(UserAlreadyProvisioned):
        provision_user(users, fake_audit_log, "user_admin", "user_new", Role.MANAGER, "hr")

    assert users.get("user_new") == existing


def test_initial_super_admin_is_created_once(fake_users):
    users = fake_users()

    first = provision_initial_super_admin(users, "user_admin", "it")
    second = provision_initial_super_admin(users, "user_admin", "it")

    assert first == second == SUPER_ADMIN
    assert users.save_count == 1


def test_initial_super_admin_cannot_overwrite_an_existing_user(fake_users):
    users = fake_users(MANAGER)

    with pytest.raises(UserAlreadyProvisioned):
        provision_initial_super_admin(users, "user_manager", "finance")

    assert users.get("user_manager") == MANAGER
