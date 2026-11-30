from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
)
from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
)
from app.documents.domain.documents import DocumentStatus, StoredFile, submit_document
from app.main import app

# fixtures client and sign_in_as come from tests/conftest.py: the real app on
# the test PostgreSQL with only Clerk verification replaced. Seeded users:
# user_admin (Super Admin, it), user_manager (Manager, finance),
# user_employee (Employee, finance), user_other (Employee, hr)

MANAGER = Principal("user_manager", ActorRole.MANAGER, "finance")
FINANCE = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "finance")
START = datetime(2026, 10, 15, 9, 0, tzinfo=UTC)
REVIEWS = ["approve", "reject"]


# a Manager's pending upload whose proposed rule lets finance see it
@pytest.fixture
def pending(client, migrated_engine):
    file = StoredFile("budget.pdf", "application/pdf", 100, "a" * 64, uuid4().hex)
    document = submit_document(MANAGER, uuid4(), file, "finance", (FINANCE,), START)
    with Session(migrated_engine) as session:
        SqlAlchemyDocumentRepository(session).save(document)
        session.commit()
    return str(document.id)


def stored(engine, document_id):
    with Session(engine) as session:
        return SqlAlchemyDocumentRepository(session).get(document_id)


def audit_trail(engine):
    with Session(engine) as session:
        records = session.scalars(select(AuditEventRecord)).all()
        return sorted((r.actor_id, r.action, r.outcome, r.target_id) for r in records)


def listed_ids(client, sign_in_as, user_id):
    sign_in_as(user_id)
    return {document["id"] for document in client.get("/documents").json()}


def test_openapi_documents_both_reviews():
    paths = app.openapi()["paths"]

    for review in REVIEWS:
        operation = paths[f"/documents/{{document_id}}/{review}"]["post"]
        assert {"200", "403", "404", "409", "422"} <= set(operation["responses"])
        assert operation["security"] == [{"HTTPBearer": []}]


# approval


def test_super_admin_approves_with_the_proposed_rules(client, sign_in_as, pending, migrated_engine):
    sign_in_as("user_admin")

    response = client.post(f"/documents/{pending}/approve")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    body = response.json()
    assert (body["id"], body["status"], body["reviewed_by"]) == (pending, "approved", "user_admin")
    assert body["reviewed_at"] is not None
    assert "access_rules" not in body and "storage_key" not in body
    assert stored(migrated_engine, pending).access_rules == (FINANCE,)
    assert audit_trail(migrated_engine) == [("user_admin", "document.approve", "success", pending)]
    # the proposed rule now applies: finance sees it, hr does not
    assert pending in listed_ids(client, sign_in_as, "user_employee")
    assert pending not in listed_ids(client, sign_in_as, "user_other")


def test_super_admin_can_replace_the_proposed_rules(client, sign_in_as, pending, migrated_engine):
    sign_in_as("user_admin")

    response = client.post(
        f"/documents/{pending}/approve",
        json={"access_rules": [
            {"effect": "allow", "subject_type": "department", "subject_value": " HR\t"},
        ]},
    )

    assert response.status_code == 200
    assert stored(migrated_engine, pending).access_rules == (
        AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "hr"),
    )
    assert pending in listed_ids(client, sign_in_as, "user_other")
    assert pending not in listed_ids(client, sign_in_as, "user_employee")


# [] is an explicit choice: no rules, so deny by default hides the document
def test_approval_with_no_rules_hides_the_document(client, sign_in_as, pending, migrated_engine):
    sign_in_as("user_admin")

    response = client.post(f"/documents/{pending}/approve", json={"access_rules": []})

    assert response.status_code == 200
    assert stored(migrated_engine, pending).access_rules == ()
    assert pending not in listed_ids(client, sign_in_as, "user_employee")


def test_null_rules_keep_the_proposed_rules(client, sign_in_as, pending, migrated_engine):
    sign_in_as("user_admin")

    response = client.post(f"/documents/{pending}/approve", json={"access_rules": None})

    assert response.status_code == 200
    assert stored(migrated_engine, pending).access_rules == (FINANCE,)


@pytest.mark.parametrize(
    "rules",
    [
        [{"effect": "allow", "subject_type": "role", "subject_value": "auditor"}],
        [{"effect": "maybe", "subject_type": "department", "subject_value": "it"}],
        [{"effect": "allow", "subject_type": "department", "subject_value": "  "}],
        [{"effect": "deny", "subject_type": "department", "subject_value": "fin\x01ance"}],
        [{"effect": "deny", "subject_type": "department", "subject_value": "\u00a0finance"}],
        [{"effect": "allow", "subject_type": "department", "subject_value": "it"}] * 51,
        "finance",
    ],
)
def test_invalid_replacement_rules_change_nothing(
    client, sign_in_as, pending, migrated_engine, rules
):
    sign_in_as("user_admin")

    response = client.post(f"/documents/{pending}/approve", json={"access_rules": rules})

    assert response.status_code == 422
    assert stored(migrated_engine, pending).status is DocumentStatus.PENDING_APPROVAL
    assert audit_trail(migrated_engine) == []


# rejection


def test_super_admin_rejects(client, sign_in_as, pending, migrated_engine):
    sign_in_as("user_admin")

    response = client.post(f"/documents/{pending}/reject")

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert (response.json()["status"], response.json()["reviewed_by"]) == ("rejected", "user_admin")
    assert stored(migrated_engine, pending).status is DocumentStatus.REJECTED
    assert audit_trail(migrated_engine) == [("user_admin", "document.reject", "success", pending)]
    # a rejected document never reaches the people its rules named
    assert pending not in listed_ids(client, sign_in_as, "user_employee")
    assert pending in listed_ids(client, sign_in_as, "user_manager")


# authorization


@pytest.mark.parametrize("caller", ["user_manager", "user_employee"])
@pytest.mark.parametrize("review", REVIEWS)
def test_only_a_super_admin_can_review_and_denials_are_audited(
    client, sign_in_as, pending, migrated_engine, caller, review
):
    sign_in_as(caller)

    response = client.post(f"/documents/{pending}/{review}")

    assert response.status_code == 403
    assert response.json() == {"detail": "Review not allowed"}
    assert response.headers["Cache-Control"] == "no-store"
    assert stored(migrated_engine, pending).status is DocumentStatus.PENDING_APPROVAL
    assert audit_trail(migrated_engine) == [(caller, f"document.{review}", "denied", pending)]


# the role check comes before the lookup: an unknown id gets the same 403
@pytest.mark.parametrize("review", REVIEWS)
def test_a_refused_caller_cannot_probe_for_document_ids(client, sign_in_as, review):
    sign_in_as("user_manager")

    response = client.post(f"/documents/{uuid4()}/{review}")

    assert response.status_code == 403


@pytest.mark.parametrize("review", REVIEWS)
def test_unprovisioned_user_is_forbidden(client, sign_in_as, pending, migrated_engine, review):
    sign_in_as("user_not_in_database")

    response = client.post(f"/documents/{pending}/{review}")

    assert response.status_code == 403
    assert response.json() == {"detail": "Access denied"}
    assert stored(migrated_engine, pending).status is DocumentStatus.PENDING_APPROVAL


@pytest.mark.parametrize("review", REVIEWS)
def test_review_without_clerk_token_is_rejected(client, pending, monkeypatch, review):
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "http://localhost:5173")

    assert client.post(f"/documents/{pending}/{review}").status_code == 401


# job titles are display text only; authorization reads the role
@pytest.mark.parametrize("review", REVIEWS)
def test_a_job_title_grants_nothing(client, sign_in_as, pending, migrated_engine, review):
    sign_in_as("user_admin")
    assert client.put(
        "/identity/users/user_manager/job-title", json={"job_title": "CEO"}
    ).status_code == 200
    sign_in_as("user_manager")

    response = client.post(f"/documents/{pending}/{review}")

    assert response.status_code == 403
    assert stored(migrated_engine, pending).status is DocumentStatus.PENDING_APPROVAL


# missing and already reviewed documents


@pytest.mark.parametrize("review", REVIEWS)
def test_unknown_document_is_404_for_a_super_admin(client, sign_in_as, migrated_engine, review):
    sign_in_as("user_admin")

    response = client.post(f"/documents/{uuid4()}/{review}")

    assert response.status_code == 404
    assert response.json() == {"detail": "Document not found"}
    assert audit_trail(migrated_engine) == []


def test_malformed_document_id_is_rejected(client, sign_in_as):
    sign_in_as("user_admin")

    assert client.post("/documents/not-a-uuid/approve").status_code == 422


@pytest.mark.parametrize("first", REVIEWS)
@pytest.mark.parametrize("second", REVIEWS)
def test_a_reviewed_document_cannot_be_reviewed_again(
    client, sign_in_as, pending, migrated_engine, first, second
):
    sign_in_as("user_admin")
    assert client.post(f"/documents/{pending}/{first}").status_code == 200

    response = client.post(f"/documents/{pending}/{second}")

    assert response.status_code == 409
    assert response.json() == {"detail": "Document is not pending approval"}
    expected = DocumentStatus.APPROVED if first == "approve" else DocumentStatus.REJECTED
    assert stored(migrated_engine, pending).status is expected
    assert [event[1] for event in audit_trail(migrated_engine)] == [f"document.{first}"]
