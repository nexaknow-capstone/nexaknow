from types import SimpleNamespace

import pytest

from app.identity.adapters.outbound.directory.clerk_contact_directory import (
    ClerkContactDirectory,
    NoContactDirectory,
)
from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.change_user_access import (
    ACCESS_ACTION,
    LastSuperAdmin,
    OwnAccessChange,
    change_user_access,
)
from app.identity.application.list_users import LIST_ACTION, list_users
from app.identity.application.load_user_for_management import UserNotFound
from app.identity.application.ports import Contact
from app.identity.domain.users import InvalidDepartment, Role, User, normalize_department

# fake_users from tests/identity/conftest.py, fake_audit_log from
# tests/conftest.py: no database or Clerk here

ADMIN = User(id="user_admin", role=Role.SUPER_ADMIN, department="it", job_title="CEO")
OTHER_ADMIN = User(id="user_admin2", role=Role.SUPER_ADMIN, department="it")
MANAGER = User(id="user_manager", role=Role.MANAGER, department="finance")
EMPLOYEE = User(id="user_employee", role=Role.EMPLOYEE, department="finance", job_title="Analyst")


class FakeDirectory:
    def __init__(self, contacts=None):
        self.contacts = contacts or {}
        self.asked: list[list[str]] = []

    def contacts_for(self, user_ids):
        self.asked.append(list(user_ids))
        return {i: c for i, c in self.contacts.items() if i in user_ids}


def audited(audit_log) -> list[tuple]:
    return [(e.actor_id, e.action, e.outcome.value, e.target_id) for e in audit_log.events]


# listing


def test_super_admin_lists_everyone_with_names_where_known(fake_users, fake_audit_log):
    directory = FakeDirectory({"user_manager": Contact("Mainul Fahim", "fahim@example.com")})

    listed = list_users(fake_users(ADMIN, MANAGER, EMPLOYEE), fake_audit_log, directory, "user_admin")

    assert [row.user for row in listed] == [EMPLOYEE, MANAGER, ADMIN]
    assert listed[1].contact == Contact("Mainul Fahim", "fahim@example.com")
    # unknown to the directory: no invented name
    assert listed[0].contact == Contact(None, None)
    assert fake_audit_log.events == []


@pytest.mark.parametrize("actor", ["user_manager", "user_employee", "user_unknown"])
def test_only_a_super_admin_may_list_users_and_refusals_are_audited(
    fake_users, fake_audit_log, actor
):
    directory = FakeDirectory()

    with pytest.raises(UserManagementDenied):
        list_users(fake_users(ADMIN, MANAGER, EMPLOYEE), fake_audit_log, directory, actor)

    assert directory.asked == []
    assert audited(fake_audit_log) == [(actor, LIST_ACTION, "denied", None)]


# changing access


def test_super_admin_changes_role_and_department(fake_users, fake_audit_log):
    users = fake_users(ADMIN, EMPLOYEE)

    updated = change_user_access(
        users, fake_audit_log, "user_admin", "user_employee", Role.MANAGER, " Finance "
    )

    assert updated == User(
        id="user_employee", role=Role.MANAGER, department="finance", job_title="Analyst"
    )
    assert users.get("user_employee") == updated
    assert audited(fake_audit_log) == [("user_admin", ACCESS_ACTION, "success", "user_employee")]


def test_an_unchanged_request_changes_and_records_nothing(fake_users, fake_audit_log):
    users = fake_users(ADMIN, EMPLOYEE)

    change_user_access(users, fake_audit_log, "user_admin", "user_employee", Role.EMPLOYEE, "finance")

    assert users.save_count == 0
    assert fake_audit_log.events == []


# the spec: Managers cannot promote Employees or alter another department;
# only a Super Admin changes access. The actor is checked before any lookup
@pytest.mark.parametrize("actor", ["user_manager", "user_employee", "user_unknown"])
def test_only_a_super_admin_may_change_access(fake_users, fake_audit_log, actor):
    users = fake_users(ADMIN, MANAGER, EMPLOYEE)

    with pytest.raises(UserManagementDenied):
        change_user_access(users, fake_audit_log, actor, "user_employee", Role.MANAGER, "finance")

    assert users.get("user_employee") == EMPLOYEE
    assert audited(fake_audit_log) == [(actor, ACCESS_ACTION, "denied", "user_employee")]


def test_nobody_changes_their_own_access(fake_users, fake_audit_log):
    users = fake_users(ADMIN, OTHER_ADMIN)

    with pytest.raises(OwnAccessChange):
        change_user_access(users, fake_audit_log, "user_admin", "user_admin", Role.EMPLOYEE, "it")

    assert users.get("user_admin") == ADMIN
    assert fake_audit_log.events == []


def test_a_super_admin_may_demote_another_while_one_remains(fake_users, fake_audit_log):
    users = fake_users(ADMIN, OTHER_ADMIN)

    change_user_access(users, fake_audit_log, "user_admin", "user_admin2", Role.MANAGER, "it")

    assert users.get("user_admin2").role is Role.MANAGER


# the last Super Admin is protected even if the count races (simulated: the
# locked count says only one remains)
def test_the_last_super_admin_cannot_be_demoted(fake_users, fake_audit_log):
    users = fake_users(ADMIN, OTHER_ADMIN)
    users.count_super_admins_for_update = lambda: 1

    with pytest.raises(LastSuperAdmin):
        change_user_access(users, fake_audit_log, "user_admin", "user_admin2", Role.EMPLOYEE, "it")

    assert users.get("user_admin2") == OTHER_ADMIN
    assert fake_audit_log.events == []


def test_unknown_target_is_reported(fake_users, fake_audit_log):
    with pytest.raises(UserNotFound):
        change_user_access(
            fake_users(ADMIN), fake_audit_log, "user_admin", "user_nobody", Role.EMPLOYEE, "hr"
        )


@pytest.mark.parametrize("department", ["", "   ", "x" * 256, "fi\nnance"])
def test_invalid_department_changes_nothing(fake_users, fake_audit_log, department):
    users = fake_users(ADMIN, EMPLOYEE)

    with pytest.raises(InvalidDepartment):
        change_user_access(users, fake_audit_log, "user_admin", "user_employee", Role.EMPLOYEE, department)

    assert users.get("user_employee") == EMPLOYEE


def test_departments_are_trimmed_and_lowercase():
    assert normalize_department("  Human Resources ") == "human resources"


# the Clerk adapter


def clerk_user(user_id, first=None, last=None, emails=(), primary=None, username=None):
    return SimpleNamespace(
        id=user_id,
        first_name=first,
        last_name=last,
        username=username,
        primary_email_address_id=primary,
        email_addresses=[SimpleNamespace(id=i, email_address=a) for i, a in emails],
    )


def test_clerk_directory_maps_name_and_primary_email():
    lister_calls = []

    def lister(ids):
        lister_calls.append(ids)
        return [
            clerk_user("user_a", "Ana", "Ruiz", [("e1", "old@x.com"), ("e2", "ana@x.com")], "e2"),
            clerk_user("user_b", username="bob"),
        ]

    contacts = ClerkContactDirectory(lister).contacts_for(["user_a", "user_b", "user_c"])

    assert contacts == {
        "user_a": Contact("Ana Ruiz", "ana@x.com"),
        "user_b": Contact("bob", None),
    }
    assert lister_calls == [["user_a", "user_b", "user_c"]]


def test_clerk_failure_returns_no_names_instead_of_failing(caplog):
    def lister(ids):
        raise RuntimeError("secret sk_test_should_not_be_logged")

    assert ClerkContactDirectory(lister).contacts_for(["user_a"]) == {}
    assert "sk_test" not in caplog.text


def test_no_secret_means_no_names():
    assert NoContactDirectory().contacts_for(["user_a"]) == {}
