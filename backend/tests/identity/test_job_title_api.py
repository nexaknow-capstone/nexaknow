import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.documents.adapters.inbound.api import get_principal
from app.documents.domain.access_policy import ActorRole, Principal
from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.application.actor_profile import ActorProfile, get_actor_profile
from app.identity.domain.users import Role, User

# fixtures client and sign_in_as come from tests/conftest.py: the real app on
# the test PostgreSQL, with only Clerk verification replaced. Seeded users:
# user_admin (Super Admin, it), user_manager (Manager, finance),
# user_employee (Employee, finance), user_other (Employee, hr)


def put_title(client, target_id, body):
    return client.put(f"/identity/users/{target_id}/job-title", json=body)


def stored_user(engine, user_id):
    with Session(engine) as session:
        return SqlAlchemyUserRepository(session).get(user_id)


def stored_events(engine):
    with Session(engine) as session:
        return [
            (e.actor_id, e.action, e.outcome, e.target_id)
            for e in session.scalars(select(AuditEventRecord))
        ]


def test_super_admin_sets_their_own_title(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")

    response = put_title(client, "user_admin", {"job_title": "CEO"})

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {
        "id": "user_admin", "role": "super_admin", "department": "it", "job_title": "CEO",
        "active": True,
    }
    assert stored_user(migrated_engine, "user_admin") == User(
        id="user_admin", role=Role.SUPER_ADMIN, department="it", job_title="CEO"
    )
    assert stored_events(migrated_engine) == [
        ("user_admin", "user.job_title_change", "success", "user_admin")
    ]


def test_me_returns_the_persisted_title(client, sign_in_as):
    sign_in_as("user_admin")
    put_title(client, "user_manager", {"job_title": "  Finance Lead "})
    sign_in_as("user_manager")

    me = client.get("/identity/me").json()

    assert me == {
        "id": "user_manager", "role": "manager", "department": "finance",
        "job_title": "Finance Lead",
    }


def test_title_can_be_cleared(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")
    put_title(client, "user_employee", {"job_title": "Analyst"})

    response = put_title(client, "user_employee", {"job_title": None})

    assert response.json()["job_title"] is None
    assert stored_user(migrated_engine, "user_employee").job_title is None


@pytest.mark.parametrize("actor", ["user_manager", "user_employee", "user_not_provisioned"])
def test_only_super_admin_may_set_titles_and_denials_are_audited(
    client, sign_in_as, migrated_engine, actor
):
    sign_in_as(actor)

    # the target does not exist: the answer is still 403, never 404
    response = put_title(client, "user_does_not_exist", {"job_title": "CEO"})

    assert response.status_code == 403
    assert response.json() == {"detail": "User management not allowed"}
    assert response.headers["Cache-Control"] == "no-store"
    assert stored_events(migrated_engine) == [
        (actor, "user.job_title_change", "denied", "user_does_not_exist")
    ]


def test_manager_cannot_title_an_employee_they_could_otherwise_manage(
    client, sign_in_as, migrated_engine
):
    sign_in_as("user_manager")

    assert put_title(client, "user_employee", {"job_title": "Analyst"}).status_code == 403
    assert stored_user(migrated_engine, "user_employee").job_title is None


def test_unknown_user_is_404_for_a_super_admin(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")

    response = put_title(client, "user_does_not_exist", {"job_title": "CEO"})

    assert response.status_code == 404
    assert response.json() == {"detail": "User not found"}
    assert stored_events(migrated_engine) == []


@pytest.mark.parametrize(
    ("body", "detail"),
    [
        ({"job_title": "   "}, "Job title cannot be blank"),
        ({"job_title": "x" * 101}, "Job title is too long"),
        ({"job_title": "C\nEO"}, "Job title contains invalid characters"),
    ],
)
def test_invalid_titles_are_rejected_without_changes(
    client, sign_in_as, migrated_engine, body, detail
):
    sign_in_as("user_admin")

    response = put_title(client, "user_manager", body)

    assert response.status_code == 422
    assert response.json() == {"detail": detail}
    assert stored_user(migrated_engine, "user_manager").job_title is None
    assert stored_events(migrated_engine) == []


@pytest.mark.parametrize("body", [{}, {"job_title": 5}, {"title": "CEO"}])
def test_malformed_bodies_are_rejected(client, sign_in_as, body):
    sign_in_as("user_admin")

    assert put_title(client, "user_manager", body).status_code == 422


def test_request_without_clerk_token_is_rejected(client, monkeypatch):
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "http://localhost:5173")

    assert put_title(client, "user_admin", {"job_title": "CEO"}).status_code == 401


# the title never reaches authorization: the profile other modules see and
# the Documents principal are the same with or without it
def test_title_does_not_reach_authorization(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")
    put_title(client, "user_employee", {"job_title": "Chief Everything Officer"})

    with Session(migrated_engine) as session:
        users = SqlAlchemyUserRepository(session)
        profile = get_actor_profile(users, "user_employee")
        principal = get_principal("user_employee", users)

    assert profile == ActorProfile("user_employee", "employee", "finance")
    assert principal == Principal("user_employee", ActorRole.EMPLOYEE, "finance")
    sign_in_as("user_employee")
    assert client.get("/documents").status_code == 200
