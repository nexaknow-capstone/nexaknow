from typing import Annotated

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.audit.infrastructure.dependencies import get_audit_log
from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.domain.users import Role, User
from app.main import app
from app.shared.infrastructure.request_session import get_session

# fixtures client and sign_in_as come from tests/conftest.py


def provision(client, user_id: str, role: str, department: str):
    return client.post(
        "/identity/users",
        json={"user_id": user_id, "role": role, "department": department},
    )


def stored_user(engine, user_id: str) -> User | None:
    with Session(engine) as session:
        return SqlAlchemyUserRepository(session).get(user_id)


def stored_events(engine) -> list[tuple]:
    with Session(engine) as session:
        return [
            (e.actor_id, e.action, e.outcome, e.target_id)
            for e in session.scalars(select(AuditEventRecord))
        ]


def test_super_admin_provisions_user_and_audit_event_together(
    client, sign_in_as, migrated_engine
):
    sign_in_as("user_admin")

    response = provision(client, "user_new", "manager", "hr")

    assert response.status_code == 201
    assert response.json() == {
        "id": "user_new", "role": "manager", "department": "hr", "job_title": None,
        "active": True,
    }
    assert stored_user(migrated_engine, "user_new") == User(
        id="user_new", role=Role.MANAGER, department="hr"
    )
    assert stored_events(migrated_engine) == [
        ("user_admin", "user.provision", "success", "user_new")
    ]


def test_manager_provisions_employee_in_own_department(client, sign_in_as, migrated_engine):
    sign_in_as("user_manager")

    response = provision(client, "user_new", "employee", "finance")

    assert response.status_code == 201
    assert stored_user(migrated_engine, "user_new").role is Role.EMPLOYEE


@pytest.mark.parametrize(
    ("role", "department"),
    [("employee", "hr"), ("manager", "finance"), ("super_admin", "finance")],
)
def test_manager_out_of_scope_is_denied_and_the_attempt_is_audited(
    client, sign_in_as, migrated_engine, role, department
):
    sign_in_as("user_manager")

    response = provision(client, "user_new", role, department)

    assert response.status_code == 403
    assert response.json() == {"detail": "User management not allowed"}
    assert stored_user(migrated_engine, "user_new") is None
    assert stored_events(migrated_engine) == [
        ("user_manager", "user.provision", "denied", "user_new")
    ]


def test_unprovisioned_actor_cannot_provision_anyone(client, sign_in_as, migrated_engine):
    sign_in_as("user_unknown")

    response = provision(client, "user_unknown", "super_admin", "it")

    assert response.status_code == 403
    assert stored_user(migrated_engine, "user_unknown") is None


def test_repeating_identical_provisioning_is_idempotent(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")

    first = provision(client, "user_new", "employee", "hr")
    second = provision(client, "user_new", "employee", "hr")

    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json() == first.json()
    assert len(stored_events(migrated_engine)) == 1


def test_existing_user_with_different_details_is_rejected(
    client, sign_in_as, migrated_engine
):
    sign_in_as("user_admin")

    response = provision(client, "user_employee", "manager", "finance")

    assert response.status_code == 409
    assert stored_user(migrated_engine, "user_employee").role is Role.EMPLOYEE
    assert stored_events(migrated_engine) == []


def test_actor_id_in_the_body_is_not_accepted(client, sign_in_as, migrated_engine):
    sign_in_as("user_manager")

    response = client.post(
        "/identity/users",
        json={"user_id": "user_new", "role": "manager", "department": "finance",
              "actor_id": "user_admin"},
    )

    assert response.status_code == 403


# a user stored as "Finance" would never match a DENY for "finance"
# (docs/decisions/0016), so departments are stored canonical
def test_department_is_stored_canonical(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")

    response = provision(client, "user_new", "employee", " Finance\t")

    assert response.status_code == 201
    assert response.json()["department"] == "finance"
    assert stored_user(migrated_engine, "user_new").department == "finance"


def test_the_same_department_in_another_case_is_the_same_user(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")

    response = provision(client, "user_employee", "employee", "FINANCE")

    assert response.status_code == 200
    assert stored_events(migrated_engine) == []


def test_a_manager_may_write_their_own_department_in_any_case(client, sign_in_as, migrated_engine):
    sign_in_as("user_manager")

    response = provision(client, "user_new", "employee", "Finance")

    assert response.status_code == 201
    assert stored_user(migrated_engine, "user_new").department == "finance"


@pytest.mark.parametrize("department", ["\t", "fin\x01ance", "\u00a0finance"])
def test_an_invalid_department_is_refused_and_nothing_is_stored(
    client, sign_in_as, migrated_engine, department
):
    sign_in_as("user_admin")

    response = provision(client, "user_new", "employee", department)

    assert response.status_code == 422
    assert stored_user(migrated_engine, "user_new") is None
    assert stored_events(migrated_engine) == []


# authorization comes first: a caller who may not provision is refused and
# audited whatever the department, never told it is invalid
def test_a_refused_caller_is_audited_even_with_an_invalid_department(
    client, sign_in_as, migrated_engine
):
    sign_in_as("user_employee")

    response = provision(client, "user_new", "employee", "\t")

    assert response.status_code == 403
    assert stored_events(migrated_engine) == [
        ("user_employee", "user.provision", "denied", "user_new")
    ]


def test_invalid_role_is_rejected(client, sign_in_as):
    sign_in_as("user_admin")

    assert provision(client, "user_new", "owner", "it").status_code == 422


# users.id must equal the Clerk session's user id exactly; an id with
# spaces or a placeholder would be stored but could never sign in
@pytest.mark.parametrize(
    "user_id",
    [
        " user_2xYzAbCdEfGhIjKlMnOpQrStUv",
        "user_2xYzAbCdEfGhIjKlMnOpQrStUv ",
        "user_2xYzAbCdEfGhIjKlMnOpQrStUv\n",
        "PEGA_AQUI_EL_CLERK_USER_ID",
        "",
        "user_",
        "USER_abc",
        "user-abc",
        "user_abc def",
        "user_abc!",
        "user_ñandu",
        "user_" + "a" * 251,
    ],
)
def test_malformed_clerk_user_id_is_rejected_and_nothing_is_stored(
    client, sign_in_as, migrated_engine, user_id
):
    sign_in_as("user_admin")

    response = provision(client, user_id, "employee", "hr")

    assert response.status_code == 422
    assert stored_user(migrated_engine, user_id) is None
    assert stored_user(migrated_engine, user_id.strip()) is None
    assert stored_events(migrated_engine) == []


def test_real_shaped_clerk_user_id_is_accepted(client, sign_in_as, migrated_engine):
    sign_in_as("user_admin")

    response = provision(client, "user_2xYzAbCdEfGhIjKlMnOpQrStUv", "manager", "finance")

    assert response.status_code == 201
    assert stored_user(migrated_engine, "user_2xYzAbCdEfGhIjKlMnOpQrStUv") == User(
        id="user_2xYzAbCdEfGhIjKlMnOpQrStUv", role=Role.MANAGER, department="finance"
    )


# sends the pending user row to PostgreSQL inside the request's transaction,
# then fails as audit storage would
class FailingAuditLog:
    def __init__(self, session: Session):
        self._session = session

    def record(self, event) -> None:
        self._session.flush()
        raise RuntimeError("audit storage unavailable")


def failing_audit_log(session: Annotated[Session, Depends(get_session)]):
    return FailingAuditLog(session)


# if anything fails after the user is written but before the commit, the
# whole request rolls back: no user, no audit event, no internal details
def test_failure_after_saving_the_user_rolls_back_everything(
    client, sign_in_as, migrated_engine
):
    sign_in_as("user_admin")
    app.dependency_overrides[get_audit_log] = failing_audit_log

    with TestClient(app, raise_server_exceptions=False) as failing_client:
        response = provision(failing_client, "user_new", "employee", "hr")

    assert response.status_code == 500
    assert "audit storage" not in response.text
    assert stored_user(migrated_engine, "user_new") is None
    assert stored_events(migrated_engine) == []
