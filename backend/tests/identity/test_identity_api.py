# fixtures client and sign_in_as come from tests/identity/conftest.py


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
