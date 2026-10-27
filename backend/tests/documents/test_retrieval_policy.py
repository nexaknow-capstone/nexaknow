from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
)
from app.documents.domain.deletion import DeletionSource
from app.documents.domain.documents import (
    StoredFile,
    is_listed_for,
    is_retrievable_for,
    submit_document,
)

# who the Copilot may draw a document from (docs/decisions/0027): approved,
# not deleted documents only; the Super Admin all of them, whatever the
# rules; everyone else only what the access policy allows

SUPER_ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
MANAGER = Principal("user_manager", ActorRole.MANAGER, "finance")
EMPLOYEE = Principal("user_employee", ActorRole.EMPLOYEE, "finance")
OTHER = Principal("user_other", ActorRole.EMPLOYEE, "hr")
EVERYONE = (SUPER_ADMIN, MANAGER, EMPLOYEE, OTHER)
START = datetime(2026, 10, 27, 9, 0, tzinfo=UTC)


def allow(subject_type, value):
    return AccessRule(RuleEffect.ALLOW, subject_type, value)


def deny(subject_type, value):
    return AccessRule(RuleEffect.DENY, subject_type, value)


FINANCE = allow(SubjectType.DEPARTMENT, "finance")
HR = allow(SubjectType.DEPARTMENT, "hr")


def approved(*rules):
    file = StoredFile("doc.pdf", "application/pdf", 10, "d" * 64, uuid4().hex)
    return submit_document(SUPER_ADMIN, uuid4(), file, "it", rules, START)


def pending(*rules):
    file = StoredFile("doc.pdf", "application/pdf", 10, "d" * 64, uuid4().hex)
    return submit_document(MANAGER, uuid4(), file, "finance", rules, START)


def deleted(document):
    return document.soft_delete(SUPER_ADMIN, START, timedelta(days=30), DeletionSource.DIRECT, "old")


# the Super Admin (the CEO): any approved, not deleted document


@pytest.mark.parametrize(
    "document",
    [
        approved(FINANCE),  # another department
        approved(HR),
        approved(),  # no rules at all
        approved(FINANCE, deny(SubjectType.ROLE, "super_admin")),  # explicit deny on the role
        approved(FINANCE, deny(SubjectType.USER, "user_admin")),  # explicit deny on the user
        approved(FINANCE, deny(SubjectType.DEPARTMENT, "it")),  # deny on their department
    ],
)
def test_the_super_admin_retrieves_every_approved_document_whatever_its_rules(document):
    assert is_retrievable_for(document, SUPER_ADMIN)


@pytest.mark.parametrize(
    "document",
    [
        pending(FINANCE),
        pending(FINANCE).reject(SUPER_ADMIN, START),
        deleted(approved(FINANCE)),
        deleted(approved()),
    ],
)
def test_nobody_retrieves_pending_rejected_or_deleted_documents(document):
    for principal in EVERYONE:
        assert not is_retrievable_for(document, principal), principal.role


def test_not_even_the_manager_who_uploaded_a_pending_document_retrieves_it():
    document = pending(FINANCE)

    assert is_listed_for(document, MANAGER)  # they still see it in their list
    assert not is_retrievable_for(document, MANAGER)


# everyone else: exactly the access policy


@pytest.mark.parametrize(
    ("rules", "expected"),
    [
        ((FINANCE,), {"user_manager", "user_employee"}),
        ((HR,), {"user_other"}),
        ((), set()),  # no rules: nobody but the Super Admin
        ((allow(SubjectType.ROLE, "manager"),), {"user_manager"}),
        ((allow(SubjectType.USER, "user_other"),), {"user_other"}),
        ((FINANCE, deny(SubjectType.USER, "user_employee")), {"user_manager"}),  # deny wins
        ((FINANCE, deny(SubjectType.ROLE, "manager")), {"user_employee"}),
    ],
)
def test_other_roles_retrieve_only_what_the_access_policy_allows(rules, expected):
    document = approved(*rules)

    retrieving = {p.user_id for p in (MANAGER, EMPLOYEE, OTHER) if is_retrievable_for(document, p)}

    assert retrieving == expected


# retrieval is separate from listing, but for everyone except the Super
# Admin an approved document is retrievable exactly when it is listed, so
# no other role's access changes
@pytest.mark.parametrize(
    "rules",
    [(FINANCE,), (HR,), (), (FINANCE, deny(SubjectType.USER, "user_employee")), (allow(SubjectType.ROLE, "employee"),)],
)
def test_for_other_roles_retrieval_matches_listing(rules):
    for document in (approved(*rules), pending(*rules), deleted(approved(*rules))):
        for principal in (MANAGER, EMPLOYEE, OTHER):
            if document.status.value == "approved" and not document.is_deleted:
                assert is_retrievable_for(document, principal) == is_listed_for(document, principal)
            else:
                assert not is_retrievable_for(document, principal)


# managing documents is unchanged: the Super Admin still lists pending ones
def test_the_super_admin_still_lists_documents_it_cannot_retrieve():
    document = pending(FINANCE)

    assert is_listed_for(document, SUPER_ADMIN)
    assert not is_retrievable_for(document, SUPER_ADMIN)
