import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.identity.adapters.outbound.persistence.models import UserRecord

# fixtures client and sign_in_as come from tests/conftest.py


def test_request_without_clerk_token_is_rejected(client, monkeypatch):
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "http://localhost:5173")

    response = client.get("/identity/users/user_employee")

    assert response.status_code == 401
    assert response.json() == {"detail": "Not authenticated"}


def test_authenticated_manager_gets_employee_in_own_department(client, sign_in_as):
    sign_in_as("user_manager")

    response = client.get("/identity/users/user_employee")

    assert response.status_code == 200
    assert response.json() == {
        "id": "user_employee",
        "role": "employee",
        "department": "finance",
        "job_title": None,
        "active": True,
    }


def test_authenticated_manager_is_forbidden_from_another_department(client, sign_in_as):
    sign_in_as("user_manager")

    response = client.get("/identity/users/user_other")

    assert response.status_code == 403
    assert response.json() == {"detail": "User management not allowed"}


def test_client_cannot_choose_the_actor_with_actor_id(client, sign_in_as):
    sign_in_as("user_employee")

    # claims to be the Super Admin; the verified identity is used instead
    response = client.get(
        "/identity/users/user_other", params={"actor_id": "user_admin"}
    )

    assert response.status_code == 403


def test_authenticated_user_without_identity_record_is_forbidden(client, sign_in_as):
    sign_in_as("user_not_provisioned")

    response = client.get("/identity/users/user_employee")

    assert response.status_code == 403


def test_unknown_target_returns_not_found(client, sign_in_as):
    sign_in_as("user_admin")

    response = client.get("/identity/users/user_missing")

    assert response.status_code == 404
    assert response.json() == {"detail": "User not found"}


# GET /identity/me: the caller's own profile, from PostgreSQL


@pytest.mark.parametrize(
    ("user_id", "role", "department"),
    [
        ("user_admin", "super_admin", "it"),
        ("user_manager", "manager", "finance"),
        ("user_employee", "employee", "finance"),
    ],
)
def test_each_role_gets_their_own_profile(client, sign_in_as, user_id, role, department):
    sign_in_as(user_id)

    response = client.get("/identity/me")

    assert response.status_code == 200
    assert response.json() == {
        "id": user_id, "role": role, "department": department, "job_title": None
    }
    assert response.headers["Cache-Control"] == "no-store"


def test_me_without_clerk_token_is_rejected(client, monkeypatch):
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "http://localhost:5173")

    response = client.get("/identity/me")

    assert response.status_code == 401


def test_me_for_unprovisioned_user_is_forbidden(client, sign_in_as):
    sign_in_as("user_not_provisioned")

    response = client.get("/identity/me")

    assert response.status_code == 403
    assert response.json() == {"detail": "User not provisioned"}
    assert response.headers["Cache-Control"] == "no-store"


def test_me_cannot_be_pointed_at_another_user(client, sign_in_as):
    sign_in_as("user_employee")

    response = client.get(
        "/identity/me", params={"user_id": "user_admin", "actor_id": "user_admin"}
    )

    assert response.status_code == 200
    assert response.json()["id"] == "user_employee"


# an Employee may not manage anyone, including themselves, yet can always
# read their own profile: the two routes answer different questions
def test_employee_reads_own_profile_but_cannot_manage_themselves(client, sign_in_as):
    sign_in_as("user_employee")

    management = client.get("/identity/users/user_employee")
    profile = client.get("/identity/me")

    assert management.status_code == 403
    assert profile.status_code == 200
    assert profile.json()["id"] == "user_employee"


def test_me_returns_current_database_values(client, sign_in_as, migrated_engine):
    with Session(migrated_engine) as session:
        session.execute(
            update(UserRecord)
            .where(UserRecord.id == "user_employee")
            .values(role="manager", department="hr")
        )
        session.commit()
    sign_in_as("user_employee")

    response = client.get("/identity/me")

    assert response.json() == {
        "id": "user_employee", "role": "manager", "department": "hr", "job_title": None
    }
