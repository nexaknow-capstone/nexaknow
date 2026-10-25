import pytest

from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.correct_user_id import (
    ID_CORRECTION_FROM,
    ID_CORRECTION_TO,
    SameUserId,
    UnexpectedUser,
    UserIdTaken,
    correct_user_id,
)
from app.identity.application.load_user_for_management import UserNotFound
from app.identity.domain.users import InvalidUserId, Role, User, check_clerk_user_id

# fake_users comes from tests/identity/conftest.py, fake_audit_log from
# tests/conftest.py: no database here

ADMIN = User(id="user_admin", role=Role.SUPER_ADMIN, department="it", job_title="CEO")
MANAGER = User(id="user_manager", role=Role.MANAGER, department="finance")
# stored before Clerk ids were validated: a leading space
BROKEN = User(id=" user_2Fahim", role=Role.MANAGER, department="finance", job_title="Lead")
NEW_ID = "user_2Fahim"

INVALID_IDS = [
    " user_2Fahim", "user_2Fahim ", "user_2Fahim\n", "PEGA_AQUI_EL_CLERK_USER_ID",
    "", "user_", "USER_abc", "user-abc", "user_abc def", "user_ñandu", "user_" + "a" * 251,
]


def audited(audit_log) -> list[tuple]:
    return [(e.actor_id, e.action, e.outcome.value, e.target_id) for e in audit_log.events]


def correct(users, audit, *, actor="user_admin", old=BROKEN.id, new=NEW_ID,
            role=Role.MANAGER, department="finance"):
    return correct_user_id(users, audit, actor, old, new, role, department)


@pytest.mark.parametrize("user_id", ["user_2xYzAbCdEf", "user_3KFrAn4LqzHhAQzJqK8sMS3uPIT"])
def test_real_clerk_ids_pass_the_domain_rule(user_id):
    assert check_clerk_user_id(user_id) == user_id


@pytest.mark.parametrize("user_id", INVALID_IDS)
def test_malformed_ids_fail_the_domain_rule(user_id):
    with pytest.raises(InvalidUserId):
        check_clerk_user_id(user_id)


def test_correction_changes_only_the_id_and_records_both_ids(fake_users, fake_audit_log):
    users = fake_users(ADMIN, BROKEN)

    corrected = correct(users, fake_audit_log)

    assert corrected == User(id=NEW_ID, role=Role.MANAGER, department="finance", job_title="Lead")
    assert users.get(NEW_ID) == corrected
    assert users.get(BROKEN.id) is None
    assert users.get("user_admin") == ADMIN
    assert users.save_count == 0
    assert audited(fake_audit_log) == [
        ("user_admin", ID_CORRECTION_FROM, "success", BROKEN.id),
        ("user_admin", ID_CORRECTION_TO, "success", NEW_ID),
    ]


@pytest.mark.parametrize("new_id", INVALID_IDS)
def test_invalid_new_id_changes_nothing(fake_users, fake_audit_log, new_id):
    users = fake_users(ADMIN, BROKEN)

    with pytest.raises(InvalidUserId):
        correct(users, fake_audit_log, new=new_id)

    assert users.get(BROKEN.id) == BROKEN
    assert fake_audit_log.events == []


@pytest.mark.parametrize(
    ("role", "department"),
    [(Role.EMPLOYEE, "finance"), (Role.MANAGER, "hr"), (Role.SUPER_ADMIN, "finance")],
)
def test_wrong_role_or_department_changes_nothing(fake_users, fake_audit_log, role, department):
    users = fake_users(ADMIN, BROKEN)

    with pytest.raises(UnexpectedUser):
        correct(users, fake_audit_log, role=role, department=department)

    assert users.get(BROKEN.id) == BROKEN
    assert fake_audit_log.events == []


# the exact id is required: a trimmed or otherwise similar id is not found
@pytest.mark.parametrize("old_id", ["user_unknown", "user_2Fahim", BROKEN.id.strip()])
def test_unknown_old_id_changes_nothing(fake_users, fake_audit_log, old_id):
    users = fake_users(ADMIN, BROKEN)

    with pytest.raises(UserNotFound):
        correct(users, fake_audit_log, old=old_id, new="user_2Other")

    assert users.get(BROKEN.id) == BROKEN
    assert fake_audit_log.events == []


def test_new_id_that_already_exists_changes_nothing(fake_users, fake_audit_log):
    users = fake_users(ADMIN, BROKEN, MANAGER)

    with pytest.raises(UserIdTaken):
        correct(users, fake_audit_log, new="user_manager")

    assert users.get(BROKEN.id) == BROKEN
    assert users.get("user_manager") == MANAGER
    assert fake_audit_log.events == []


def test_same_old_and_new_id_is_refused(fake_users, fake_audit_log):
    users = fake_users(ADMIN, MANAGER)

    with pytest.raises(SameUserId):
        correct(users, fake_audit_log, old="user_manager", new="user_manager")

    assert fake_audit_log.events == []


# the actor is checked before anything is looked up; the refusal is audited
@pytest.mark.parametrize("actor", ["user_manager", "user_not_provisioned"])
def test_only_a_super_admin_may_correct_ids(fake_users, fake_audit_log, actor):
    users = fake_users(ADMIN, BROKEN, MANAGER)

    with pytest.raises(UserManagementDenied):
        correct(users, fake_audit_log, actor=actor)

    assert users.get(BROKEN.id) == BROKEN
    assert audited(fake_audit_log) == [(actor, ID_CORRECTION_FROM, "denied", BROKEN.id)]
