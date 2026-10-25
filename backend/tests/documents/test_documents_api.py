from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.documents.adapters.inbound import api
from app.documents.adapters.inbound.api import UnknownRole, to_principal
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
from app.documents.domain.documents import StoredFile, submit_document
from app.identity.application.actor_profile import ActorProfile

# fixtures client and sign_in_as come from tests/conftest.py: real app and
# PostgreSQL, with only Clerk verification replaced. The callers below match
# SEEDED_USERS there; user_other_manager is an uploader who never signs in

ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
MANAGER = Principal("user_manager", ActorRole.MANAGER, "finance")
OTHER_MANAGER = Principal("user_other_manager", ActorRole.MANAGER, "finance")

START = datetime(2026, 10, 15, 9, 0, tzinfo=UTC)

LISTING_FIELDS = {
    "id",
    "filename",
    "content_type",
    "size_bytes",
    "owning_department",
    "uploaded_by",
    "uploaded_at",
    "status",
    "reviewed_by",
    "reviewed_at",
    "deletion_request",
}


def allow(subject_type, value):
    return AccessRule(RuleEffect.ALLOW, subject_type, value)


def deny(subject_type, value):
    return AccessRule(RuleEffect.DENY, subject_type, value)


def upload(uploader, rules, minute):
    file = StoredFile(f"{minute}.pdf", "application/pdf", 100, "a" * 64, uuid4().hex)
    return submit_document(
        uploader, uuid4(), file, uploader.department, tuple(rules), START + timedelta(minutes=minute)
    )


# one document per visibility case, saved through the real repository;
# returns their ids by name
@pytest.fixture
def documents(client, migrated_engine):
    finance = allow(SubjectType.DEPARTMENT, "finance")
    seeded = {
        "approved_for_finance": upload(ADMIN, [finance], 1),
        "manager_pending": upload(MANAGER, [finance], 2),
        "other_manager_pending": upload(OTHER_MANAGER, [finance], 3),
        "manager_rejected": upload(MANAGER, [finance], 4).reject(ADMIN, START),
        "finance_except_employee": upload(
            ADMIN, [finance, deny(SubjectType.USER, "user_employee")], 5
        ),
        "approved_for_hr": upload(ADMIN, [allow(SubjectType.DEPARTMENT, "hr")], 6),
        "approved_without_rules": upload(ADMIN, [], 7),
    }
    with Session(migrated_engine) as session:
        repository = SqlAlchemyDocumentRepository(session)
        for document in seeded.values():
            repository.save(document)
        session.commit()
    return {name: str(document.id) for name, document in seeded.items()}


def listed_ids(client):
    response = client.get("/documents")
    assert response.status_code == 200
    return {document["id"] for document in response.json()}


# the access policy enforced end to end over HTTP, per caller
@pytest.mark.parametrize(
    ("caller", "visible"),
    [
        ("user_admin", {
            "approved_for_finance", "manager_pending", "other_manager_pending",
            "manager_rejected", "finance_except_employee", "approved_for_hr",
            "approved_without_rules",
        }),
        ("user_manager", {
            "approved_for_finance", "manager_pending", "manager_rejected",
            "finance_except_employee",
        }),
        ("user_employee", {"approved_for_finance"}),
        ("user_other", {"approved_for_hr"}),
    ],
)
def test_each_caller_sees_only_documents_the_policy_allows(
    client, sign_in_as, documents, caller, visible
):
    sign_in_as(caller)

    assert listed_ids(client) == {documents[name] for name in visible}


# a job title is display data (docs/decisions/0015): giving an Employee the
# title "CEO" changes nothing in what they may see
def test_a_job_title_does_not_change_the_listing(client, sign_in_as, documents):
    sign_in_as("user_employee")
    without_title = listed_ids(client)
    sign_in_as("user_admin")
    assert client.put(
        "/identity/users/user_employee/job-title", json={"job_title": "CEO"}
    ).status_code == 200

    sign_in_as("user_employee")
    with_title = listed_ids(client)

    assert with_title == without_title == {documents["approved_for_finance"]}


def test_listing_exposes_no_storage_details_or_access_rules(client, sign_in_as, documents):
    sign_in_as("user_admin")

    response = client.get("/documents")

    assert response.headers["Cache-Control"] == "no-store"
    for document in response.json():
        assert set(document) == LISTING_FIELDS


def test_listing_is_newest_first_with_backend_values(client, sign_in_as, documents):
    sign_in_as("user_manager")

    listing = client.get("/documents").json()

    assert [d["filename"] for d in listing] == ["5.pdf", "4.pdf", "2.pdf", "1.pdf"]
    rejected = listing[1]
    assert rejected["status"] == "rejected"
    assert rejected["uploaded_by"] == "user_manager"
    assert rejected["reviewed_by"] == "user_admin"
    assert listing[2]["status"] == "pending_approval"


def test_no_visible_documents_is_an_empty_list(client, sign_in_as):
    sign_in_as("user_employee")

    assert client.get("/documents").json() == []


def test_request_without_clerk_token_is_rejected(client, monkeypatch):
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "http://localhost:5173")

    response = client.get("/documents")

    assert response.status_code == 401


def test_unprovisioned_user_is_forbidden(client, sign_in_as, documents):
    sign_in_as("user_not_in_database")

    response = client.get("/documents")

    assert response.status_code == 403
    assert response.headers["Cache-Control"] == "no-store"
    assert "id" not in response.text


# the caller comes only from the verified session: a query parameter
# naming another user changes nothing
def test_client_cannot_choose_the_caller(client, sign_in_as, documents):
    sign_in_as("user_employee")

    response = client.get("/documents", params={"user_id": "user_admin"})

    assert {d["id"] for d in response.json()} == {documents["approved_for_finance"]}


# a role Identity may add later is not silently treated as any known role
def test_unknown_role_is_forbidden(client, sign_in_as, monkeypatch):
    monkeypatch.setattr(
        api, "get_actor_profile", lambda users, actor_id: ActorProfile(actor_id, "auditor", "it")
    )
    sign_in_as("user_admin")

    response = client.get("/documents")

    assert response.status_code == 403
    assert response.headers["Cache-Control"] == "no-store"


def test_profile_becomes_a_documents_principal():
    profile = ActorProfile("user_manager", "manager", "finance")

    assert to_principal(profile) == MANAGER


def test_unknown_role_is_not_translated():
    with pytest.raises(UnknownRole):
        to_principal(ActorProfile("user_x", "auditor", "it"))
