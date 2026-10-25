import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.application.ports import Contact
from app.identity.domain.users import Role, User
from app.identity.infrastructure.dependencies import get_contact_directory
from app.main import app

# fixtures client and sign_in_as come from tests/conftest.py: the real app on
# the test PostgreSQL with only Clerk verification replaced. Seeded users:
# user_admin (Super Admin, it), user_manager (Manager, finance),
# user_employee (Employee, finance), user_other (Employee, hr). The Clerk
# contact lookup is replaced by a fixed directory


class Directory:
    def contacts_for(self, user_ids):
        known = {"user_manager": Contact("Mainul Fahim", "fahim@example.com")}
        return {i: known[i] for i in user_ids if i in known}


@pytest.fixture(autouse=True)
def directory():
    app.dependency_overrides[get_contact_directory] = lambda: Directory()


def stored(engine, user_id) -> User | None:
    with Session(engine) as session:
        return SqlAlchemyUserRepository(session).get(user_id)


def events(engine) -> list[tuple]:
    with Session(engine) as session:
        return sorted(
            (e.actor_id, e.action, e.outcome, e.target_id)
            for e in session.scalars(select(AuditEventRecord))
        )


def set_access(client, target, role, department):
    return client.put(
        f"/identity/users/{target}/access", json={"role": role, "department": department}
    )


# listing


def test_super_admin_lists_users_from_postgresql(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")

    response = client.get("/identity/users")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    body = response.json()
    assert [u["id"] for u in body] == ["user_employee", "user_other", "user_manager", "user_admin"]
    manager = next(u for u in body if u["id"] == "user_manager")
    assert manager == {
        "id": "user_manager", "role": "manager", "department": "finance", "job_title": None,
        "active": True,
        "name": "Mainul Fahim", "email": "fahim@example.com",
    }
    assert next(u for u in body if u["id"] == "user_other")["name"] is None
    assert events(migrated_engine) == []


@pytest.mark.parametrize("caller", ["user_manager", "user_employee", "user_not_in_database"])
def test_others_cannot_list_users_and_the_attempt_is_audited(
    client, sign_in_as, migrated_engine, caller
):
    sign_in_as(caller)

    response = client.get("/identity/users")

    assert response.status_code == 403
    assert response.headers["Cache-Control"] == "no-store"
    assert events(migrated_engine) == [(caller, "user.list", "denied", None)]


# changing access


def test_super_admin_promotes_an_employee_and_it_is_audited(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")

    response = set_access(client, "user_employee", "manager", " Finance ")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json()["role"] == "manager"
    assert stored(migrated_engine, "user_employee") == User(
        id="user_employee", role=Role.MANAGER, department="finance"
    )
    assert events(migrated_engine) == [
        ("user_admin", "user.access_change", "success", "user_employee")
    ]


# the new role applies at once: the next request reads it from PostgreSQL
def test_the_new_role_takes_effect_on_the_next_request(client, sign_in_as):
    sign_in_as("user_admin")
    set_access(client, "user_employee", "manager", "finance")
    sign_in_as("user_employee")

    assert client.get("/identity/me").json()["role"] == "manager"


# specification: Managers cannot promote Employees or alter another department
@pytest.mark.parametrize(
    ("caller", "target", "role", "department"),
    [
        ("user_manager", "user_employee", "manager", "finance"),
        ("user_manager", "user_other", "employee", "finance"),
        ("user_employee", "user_employee", "super_admin", "finance"),
        ("user_not_in_database", "user_employee", "manager", "finance"),
    ],
)
def test_only_a_super_admin_changes_access_and_refusals_are_audited(
    client, sign_in_as, migrated_engine, caller, target, role, department
):
    before = stored(migrated_engine, target)
    sign_in_as(caller)

    response = set_access(client, target, role, department)

    assert response.status_code == 403
    assert stored(migrated_engine, target) == before
    assert events(migrated_engine) == [(caller, "user.access_change", "denied", target)]


def test_a_super_admin_cannot_change_their_own_access(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")

    response = set_access(client, "user_admin", "employee", "it")

    assert response.status_code == 409
    assert response.json() == {"detail": "You cannot change your own role or department"}
    assert stored(migrated_engine, "user_admin").role is Role.SUPER_ADMIN


def test_unknown_user_is_404(client, sign_in_as):
    sign_in_as("user_admin")

    assert set_access(client, "user_nobody", "employee", "it").status_code == 404


@pytest.mark.parametrize(
    "body",
    [{"role": "owner", "department": "it"}, {"role": "employee", "department": "   "},
     {"role": "employee"}, {"department": "it"}],
)
def test_invalid_requests_change_nothing(client, sign_in_as, migrated_engine, body):
    sign_in_as("user_admin")

    response = client.put("/identity/users/user_employee/access", json=body)

    assert response.status_code == 422
    assert stored(migrated_engine, "user_employee").role is Role.EMPLOYEE


# job titles are display data and grant nothing
def test_a_job_title_grants_no_user_administration(client, sign_in_as):
    sign_in_as("user_admin")
    client.put("/identity/users/user_manager/job-title", json={"job_title": "CEO"})
    sign_in_as("user_manager")

    assert client.get("/identity/users").status_code == 403
    assert set_access(client, "user_employee", "manager", "finance").status_code == 403
