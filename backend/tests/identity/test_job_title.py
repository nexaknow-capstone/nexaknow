import pytest

from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.load_user_for_management import UserNotFound
from app.identity.application.provision_user import provision_user
from app.identity.application.set_job_title import JOB_TITLE_ACTION, set_job_title
from app.identity.domain.users import InvalidJobTitle, Role, User, normalize_job_title

ADMIN = User(id="user_admin", role=Role.SUPER_ADMIN, department="it")
MANAGER = User(id="user_manager", role=Role.MANAGER, department="finance")
EMPLOYEE = User(id="user_employee", role=Role.EMPLOYEE, department="finance")


def events(audit):
    return [(e.actor_id, e.action, e.outcome.value, e.target_id) for e in audit.events]


# domain


@pytest.mark.parametrize(
    ("raw", "title"), [(None, None), ("CEO", "CEO"), ("  Head of Finance  ", "Head of Finance")]
)
def test_job_title_is_trimmed(raw, title):
    assert normalize_job_title(raw) == title


@pytest.mark.parametrize("raw", ["", "   ", "x" * 101, "C\nEO", "C\x00EO", "C\tEO"])
def test_blank_long_or_unsafe_job_titles_are_rejected(raw):
    with pytest.raises(InvalidJobTitle):
        normalize_job_title(raw)


def test_job_title_at_the_length_limit_is_accepted():
    assert normalize_job_title("x" * 100) == "x" * 100


# surrounding whitespace, line breaks included, is trimmed like spaces
def test_surrounding_line_breaks_are_trimmed():
    assert normalize_job_title("\tCEO\n") == "CEO"


def test_a_user_cannot_hold_an_unnormalized_title():
    with pytest.raises(InvalidJobTitle):
        User(id="user_x", role=Role.EMPLOYEE, department="it", job_title=" CEO ")


# provisioning ignores the title (docs/decisions/0007, 0015)


def test_provisioning_an_existing_user_who_has_a_title_is_still_the_same(
    fake_users, fake_audit_log
):
    titled = User(id="user_new", role=Role.MANAGER, department="hr", job_title="Head of HR")
    users = fake_users(ADMIN, titled)

    result = provision_user(users, fake_audit_log, "user_admin", "user_new", Role.MANAGER, "hr")

    assert result.created is False
    assert result.user.job_title == "Head of HR"
    assert users.save_count == 0


# use case


def test_super_admin_sets_a_title_and_it_is_audited(fake_users, fake_audit_log):
    users = fake_users(ADMIN, MANAGER)

    updated = set_job_title(users, fake_audit_log, "user_admin", "user_manager", "  CFO ")

    assert updated == User(id="user_manager", role=Role.MANAGER, department="finance", job_title="CFO")
    assert users.get("user_manager") == updated
    assert events(fake_audit_log) == [("user_admin", JOB_TITLE_ACTION, "success", "user_manager")]


def test_super_admin_can_set_their_own_title_and_clear_it(fake_users, fake_audit_log):
    users = fake_users(ADMIN)

    assert set_job_title(users, fake_audit_log, "user_admin", "user_admin", "CEO").job_title == "CEO"
    assert set_job_title(users, fake_audit_log, "user_admin", "user_admin", None).job_title is None


def test_only_the_title_changes(fake_users, fake_audit_log):
    users = fake_users(ADMIN, EMPLOYEE)

    updated = set_job_title(users, fake_audit_log, "user_admin", "user_employee", "Analyst")

    assert (updated.role, updated.department) == (EMPLOYEE.role, EMPLOYEE.department)


# a Manager may manage Employees in their department, but titles are Super
# Admin only; the target is never looked up for a denied actor
@pytest.mark.parametrize("actor_id", ["user_manager", "user_employee", "user_unknown"])
def test_others_are_denied_before_the_target_is_looked_up(fake_users, fake_audit_log, actor_id):
    users = fake_users(ADMIN, MANAGER, EMPLOYEE)

    with pytest.raises(UserManagementDenied):
        set_job_title(users, fake_audit_log, actor_id, "user_does_not_exist", "CEO")

    assert events(fake_audit_log) == [(actor_id, JOB_TITLE_ACTION, "denied", "user_does_not_exist")]
    assert users.save_count == 0


def test_unknown_target_is_reported_to_a_super_admin(fake_users, fake_audit_log):
    with pytest.raises(UserNotFound):
        set_job_title(fake_users(ADMIN), fake_audit_log, "user_admin", "user_unknown", "CEO")

    assert fake_audit_log.events == []


def test_invalid_title_changes_and_audits_nothing(fake_users, fake_audit_log):
    users = fake_users(ADMIN, MANAGER)

    with pytest.raises(InvalidJobTitle):
        set_job_title(users, fake_audit_log, "user_admin", "user_manager", "   ")

    assert users.get("user_manager") == MANAGER
    assert fake_audit_log.events == []
