from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.documents.application.review_document import (
    DocumentNotFound,
    approve_document,
    reject_document,
)
from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
)
from app.documents.domain.documents import (
    DocumentStatus,
    InvalidDocumentTransition,
    ReviewNotAllowed,
    StoredFile,
    submit_document,
)

# fixtures document_repository from tests/documents/conftest.py;
# fake_audit_log from tests/conftest.py

SUPER_ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
MANAGER = Principal("user_manager", ActorRole.MANAGER, "finance")
EMPLOYEE = Principal("user_employee", ActorRole.EMPLOYEE, "finance")

FINANCE = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "finance")
FILE = StoredFile("budget.pdf", "application/pdf", 10, "c" * 64, "key")


@pytest.fixture
def pending(document_repository):
    document = submit_document(
        MANAGER, uuid4(), FILE, "finance", (FINANCE,), datetime.now(UTC)
    )
    document_repository.save(document)
    return document


def audited(audit_log) -> list[tuple]:
    return [(e.actor_id, e.action, e.outcome.value, e.target_id) for e in audit_log.events]


def test_super_admin_approves_and_it_is_saved_and_audited(
    document_repository, fake_audit_log, pending
):
    approved = approve_document(document_repository, fake_audit_log, SUPER_ADMIN, pending.id)

    assert approved.status is DocumentStatus.APPROVED
    assert document_repository.get(pending.id) == approved
    assert audited(fake_audit_log) == [
        ("user_admin", "document.approve", "success", str(pending.id))
    ]


def test_super_admin_can_replace_rules_when_approving(
    document_repository, fake_audit_log, pending
):
    replacement = (AccessRule(RuleEffect.ALLOW, SubjectType.ROLE, "employee"),)

    approve_document(document_repository, fake_audit_log, SUPER_ADMIN, pending.id, replacement)

    assert document_repository.get(pending.id).access_rules == replacement


def test_super_admin_rejects_and_it_is_saved_and_audited(
    document_repository, fake_audit_log, pending
):
    rejected = reject_document(document_repository, fake_audit_log, SUPER_ADMIN, pending.id)

    assert rejected.status is DocumentStatus.REJECTED
    assert document_repository.get(pending.id).status is DocumentStatus.REJECTED
    assert audited(fake_audit_log) == [
        ("user_admin", "document.reject", "success", str(pending.id))
    ]


@pytest.mark.parametrize("reviewer", [MANAGER, EMPLOYEE])
@pytest.mark.parametrize(
    ("review", "action"),
    [(approve_document, "document.approve"), (reject_document, "document.reject")],
)
def test_non_super_admin_is_denied_and_audited_without_a_change(
    document_repository, fake_audit_log, pending, reviewer, review, action
):
    with pytest.raises(ReviewNotAllowed):
        review(document_repository, fake_audit_log, reviewer, pending.id)

    assert document_repository.get(pending.id) == pending
    assert audited(fake_audit_log) == [(reviewer.user_id, action, "denied", str(pending.id))]


# the role check comes first: a refused reviewer gets the same answer
# whether or not the document exists
def test_non_super_admin_cannot_probe_for_unknown_documents(document_repository, fake_audit_log):
    with pytest.raises(ReviewNotAllowed):
        approve_document(document_repository, fake_audit_log, MANAGER, uuid4())


def test_unknown_document_is_reported_to_super_admin(document_repository, fake_audit_log):
    with pytest.raises(DocumentNotFound):
        approve_document(document_repository, fake_audit_log, SUPER_ADMIN, uuid4())

    assert fake_audit_log.events == []


def test_already_reviewed_document_cannot_be_reviewed_again(
    document_repository, fake_audit_log, pending
):
    reject_document(document_repository, fake_audit_log, SUPER_ADMIN, pending.id)

    with pytest.raises(InvalidDocumentTransition):
        approve_document(document_repository, fake_audit_log, SUPER_ADMIN, pending.id)

    assert document_repository.get(pending.id).status is DocumentStatus.REJECTED
