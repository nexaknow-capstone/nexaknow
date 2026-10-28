import pytest
from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.identity.adapters.inbound.authentication import (
    get_active_user_id,
    get_authenticated_user_id,
)
from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.application.ports import Contact
from app.identity.domain.users import User
from app.identity.infrastructure.dependencies import get_contact_directory
from app.main import app

# offboarding (docs/decisions/0023). Fixtures client and sign_in_as come from
# tests/conftest.py: the real app on the test PostgreSQL with only Clerk
# verification replaced, so a disabled user here still has a "valid" Clerk
# session, exactly as after offboarding in production. Seeded users:
# user_admin (Super Admin, it), user_manager (Manager, finance),
# user_employee (Employee, finance), user_other (Employee, hr)

# one endpoint per module: a disabled account must be refused by all of them
PROTECTED = [
    ("GET", "/identity/me"),
    ("GET", "/identity/users"),
    ("GET", "/documents"),
    ("GET", "/documents/deletion-requests"),
    ("GET", "/audit/events"),
    ("GET", "/knowledge/status"),
    ("GET", "/ai/status"),
    ("POST", "/ai/ask"),
]


@pytest.fixture(autouse=True)
def directory():
    app.dependency_overrides[get_contact_directory] = lambda: NoContacts()


class NoContacts:
    def contacts_for(self, user_ids) -> dict[str, Contact]:
        return {}


def stored(engine, user_id) -> User | None:
    with Session(engine) as session:
        return SqlAlchemyUserRepository(session).get(user_id)


def events(engine) -> list[tuple]:
    with Session(engine) as session:
        return sorted(
            (e.actor_id, e.action, e.outcome, e.target_id)
            for e in session.scalars(select(AuditEventRecord))
        )


def set_status(client, target, active):
    return client.put(f"/identity/users/{target}/status", json={"active": active})


def call(client, method, path):
    return client.request(method, path, json={"question": "x"} if method == "POST" else None)


def test_super_admin_disables_a_user_and_the_change_is_audited(
    client, sign_in_as, migrated_engine
):
    sign_in_as("user_admin")

    response = set_status(client, "user_employee", False)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json() == {
        "id": "user_employee", "role": "employee", "department": "finance",
        "job_title": None, "active": False,
    }
    user = stored(migrated_engine, "user_employee")
    assert user.is_disabled
    # offboarding keeps the record, its role and its department
    assert (user.role.value, user.department) == ("employee", "finance")
    assert events(migrated_engine) == [
        ("user_admin", "user.disable", "success", "user_employee")
    ]


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_a_disabled_user_is_refused_everywhere_even_with_a_valid_session(
    client, sign_in_as, migrated_engine, method, path
):
    sign_in_as("user_admin")
    set_status(client, "user_manager", False)

    sign_in_as("user_manager")
    response = call(client, method, path)

    assert response.status_code == 403
    assert response.json() == {"detail": "Account disabled"}
    assert response.headers["Cache-Control"] == "no-store"
    # the attempt is audited as an unauthorized access attempt
    assert ("user_manager", "user.disabled_access", "denied", None) in events(migrated_engine)


def test_a_disabled_super_admin_loses_every_administrative_power(
    client, sign_in_as, migrated_engine
):
    # a second Super Admin, so one can disable the other
    sign_in_as("user_admin")
    client.post(
        "/identity/users",
        json={"user_id": "user_second", "role": "super_admin", "department": "it"},
    )
    set_status(client, "user_second", False)

    sign_in_as("user_second")

    assert client.get("/identity/users").status_code == 403
    assert set_status(client, "user_employee", False).status_code == 403
    assert not stored(migrated_engine, "user_employee").is_disabled


def test_re_enabling_restores_access_and_is_audited(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")
    set_status(client, "user_employee", False)

    response = set_status(client, "user_employee", True)

    assert response.status_code == 200
    assert response.json()["active"] is True
    assert not stored(migrated_engine, "user_employee").is_disabled
    sign_in_as("user_employee")
    assert client.get("/identity/me").status_code == 200
    assert ("user_admin", "user.enable", "success", "user_employee") in events(migrated_engine)


def test_an_unchanged_status_changes_and_records_nothing(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")

    response = set_status(client, "user_employee", True)

    assert response.status_code == 200
    assert response.json()["active"] is True
    assert events(migrated_engine) == []


@pytest.mark.parametrize("actor", ["user_manager", "user_employee"])
def test_only_a_super_admin_may_disable_and_refusals_are_audited(
    client, sign_in_as, migrated_engine, actor
):
    sign_in_as(actor)

    response = set_status(client, "user_employee", False)

    assert response.status_code == 403
    assert response.json() == {"detail": "User management not allowed"}
    assert not stored(migrated_engine, "user_employee").is_disabled
    assert events(migrated_engine) == [(actor, "user.disable", "denied", "user_employee")]


# the only Super Admin can never lock everyone out by disabling themselves
def test_nobody_can_disable_their_own_account(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")

    response = set_status(client, "user_admin", False)

    assert response.status_code == 409
    assert response.json() == {"detail": "You cannot disable or enable your own account"}
    assert not stored(migrated_engine, "user_admin").is_disabled


def test_an_unknown_user_is_not_found(client, sign_in_as):
    sign_in_as("user_admin")

    assert set_status(client, "user_does_not_exist", False).status_code == 404


@pytest.mark.parametrize("body", [{}, {"active": "no"}, {"active": 0}, {"disabled": True}])
def test_an_invalid_body_is_rejected(client, sign_in_as, migrated_engine, body):
    sign_in_as("user_admin")

    response = client.put("/identity/users/user_employee/status", json=body)

    assert response.status_code == 422
    assert not stored(migrated_engine, "user_employee").is_disabled


def test_the_user_list_shows_who_is_disabled(client, sign_in_as):
    sign_in_as("user_admin")
    set_status(client, "user_other", False)

    body = client.get("/identity/users").json()

    assert {u["id"]: u["active"] for u in body} == {
        "user_admin": True, "user_manager": True, "user_employee": True, "user_other": False,
    }


def test_an_unauthenticated_request_is_refused_before_any_lookup(client, monkeypatch):
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "http://localhost:5173")
    assert set_status(client, "user_employee", False).status_code == 401


def dependency_paths(dependant, trail=()):
    for child in dependant.dependencies:
        yield (*trail, child.call)
        yield from dependency_paths(child, (*trail, child.call))


# FastAPI keeps each included router as a wrapper around its original router
def api_routes(routes):
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "original_router"):
            yield from api_routes(route.original_router.routes)


# structural guard: an endpoint that reads the Clerk session directly would
# skip the disabled-account check, so every route that authenticates must do
# it through get_active_user_id
def test_every_authenticated_route_checks_the_account_is_active():
    authenticated = 0
    for route in api_routes(app.routes):
        for path in dependency_paths(route.dependant):
            if path[-1] is get_authenticated_user_id:
                authenticated += 1
                assert len(path) >= 2 and path[-2] is get_active_user_id, route.path
    assert authenticated >= 20
