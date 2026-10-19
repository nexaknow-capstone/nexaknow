from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.identity.adapters.inbound import authentication
from app.identity.adapters.inbound.authentication import get_authenticated_user_id
from app.identity.infrastructure.clerk_config import (
    ClerkConfigurationError,
    get_clerk_options,
)
from app.main import app


@pytest.fixture
def clerk_env(monkeypatch):
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv(
        "CLERK_AUTHORIZED_PARTIES", "http://localhost:5173, https://app.example"
    )
    monkeypatch.delenv("CLERK_JWT_KEY", raising=False)


def fake_request(headers: dict[str, str]):
    return SimpleNamespace(headers=headers)


def test_request_without_token_is_rejected_by_clerk_verification(clerk_env):
    # real Clerk SDK path: a missing token is rejected locally, no network
    with pytest.raises(HTTPException) as error:
        get_authenticated_user_id(fake_request({}), None)

    assert error.value.status_code == 401
    assert error.value.detail == "Not authenticated"


def test_signed_in_request_returns_the_clerk_user_id(clerk_env, monkeypatch):
    signed_in = SimpleNamespace(is_signed_in=True, payload={"sub": "user_abc"})
    monkeypatch.setattr(authentication, "authenticate_request", lambda r, o: signed_in)

    assert get_authenticated_user_id(fake_request({}), None) == "user_abc"


def test_authorized_parties_are_read_from_environment(clerk_env):
    options = get_clerk_options()

    assert options.authorized_parties == ["http://localhost:5173", "https://app.example"]
    assert options.accepts_token == ["session_token"]


def test_missing_clerk_configuration_is_rejected_without_exposing_values(monkeypatch):
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.delenv("CLERK_AUTHORIZED_PARTIES", raising=False)

    with pytest.raises(ClerkConfigurationError) as error:
        get_clerk_options()

    assert "sk_test_fake" not in str(error.value)


# the Bearer header only helps Swagger send the token; Clerk still decides
def test_bearer_header_alone_does_not_authenticate(clerk_env, monkeypatch):
    signed_out = SimpleNamespace(is_signed_in=False, payload=None)
    monkeypatch.setattr(authentication, "authenticate_request", lambda r, o: signed_out)
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="any-token")

    with pytest.raises(HTTPException) as error:
        get_authenticated_user_id(fake_request({}), credentials)

    assert error.value.status_code == 401


def test_openapi_documents_bearer_auth_on_protected_endpoints_only():
    schema = app.openapi()

    assert schema["components"]["securitySchemes"]["HTTPBearer"] == {
        "type": "http",
        "scheme": "bearer",
    }
    paths = schema["paths"]
    assert paths["/identity/users"]["post"]["security"] == [{"HTTPBearer": []}]
    assert paths["/identity/users/{target_id}"]["get"]["security"] == [{"HTTPBearer": []}]
    assert paths["/identity/me"]["get"]["security"] == [{"HTTPBearer": []}]
    assert paths["/documents"]["get"]["security"] == [{"HTTPBearer": []}]
    assert paths["/documents"]["post"]["security"] == [{"HTTPBearer": []}]
    assert "security" not in paths["/health"]["get"]
