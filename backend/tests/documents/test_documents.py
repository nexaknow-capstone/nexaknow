from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
)
from app.documents.domain.documents import (
    Document,
    DocumentStatus,
    InvalidDocumentTransition,
    ReviewNotAllowed,
    StoredFile,
    UploadNotAllowed,
    is_listed_for,
    submit_document,
)

NOW = datetime(2026, 10, 12, 9, 0, tzinfo=UTC)
LATER = datetime(2026, 10, 12, 10, 0, tzinfo=UTC)

SUPER_ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
MANAGER = Principal("user_manager", ActorRole.MANAGER, "finance")
EMPLOYEE = Principal("user_employee", ActorRole.EMPLOYEE, "finance")

FILE = StoredFile(
    filename="budget.pdf",
    content_type="application/pdf",
    size_bytes=1024,
    sha256="a" * 64,
    storage_key="generated-key",
)
FINANCE_ONLY = (AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "finance"),)


def submit(uploader: Principal, department: str = "finance") -> Document:
    return submit_document(uploader, uuid4(), FILE, department, FINANCE_ONLY, NOW)


def test_super_admin_upload_is_approved_immediately():
    document = submit(SUPER_ADMIN, department="hr")

    assert document.status is DocumentStatus.APPROVED
    assert (document.reviewed_by, document.reviewed_at) == ("user_admin", NOW)


def test_manager_upload_in_own_department_waits_for_review():
    document = submit(MANAGER)

    assert document.status is DocumentStatus.PENDING_APPROVAL
    assert document.reviewed_by is None
    assert document.uploaded_by == "user_manager"


def test_manager_cannot_upload_into_another_department():
    with pytest.raises(UploadNotAllowed):
        submit(MANAGER, department="hr")


def test_employee_cannot_upload():
    with pytest.raises(UploadNotAllowed):
        submit(EMPLOYEE)


def test_super_admin_approves_pending_document():
    approved = submit(MANAGER).approve(SUPER_ADMIN, LATER)

    assert approved.status is DocumentStatus.APPROVED
    assert (approved.reviewed_by, approved.reviewed_at) == ("user_admin", LATER)
    assert approved.access_rules == FINANCE_ONLY


def test_super_admin_can_replace_proposed_rules_on_approval():
    replacement = (AccessRule(RuleEffect.ALLOW, SubjectType.USER, "user_cfo"),)

    approved = submit(MANAGER).approve(SUPER_ADMIN, LATER, access_rules=replacement)

    assert approved.access_rules == replacement


def test_super_admin_rejects_pending_document():
    rejected = submit(MANAGER).reject(SUPER_ADMIN, LATER)

    assert rejected.status is DocumentStatus.REJECTED
    assert rejected.reviewed_by == "user_admin"


@pytest.mark.parametrize("reviewer", [MANAGER, EMPLOYEE])
def test_only_super_admin_can_review(reviewer):
    pending = submit(MANAGER)

    with pytest.raises(ReviewNotAllowed):
        pending.approve(reviewer, LATER)
    with pytest.raises(ReviewNotAllowed):
        pending.reject(reviewer, LATER)


def test_rejected_document_cannot_be_approved_later():
    rejected = submit(MANAGER).reject(SUPER_ADMIN, LATER)

    with pytest.raises(InvalidDocumentTransition):
        rejected.approve(SUPER_ADMIN, LATER)


def test_approval_is_one_time():
    approved = submit(MANAGER).approve(SUPER_ADMIN, LATER)

    with pytest.raises(InvalidDocumentTransition):
        approved.approve(SUPER_ADMIN, LATER)
    with pytest.raises(InvalidDocumentTransition):
        approved.reject(SUPER_ADMIN, LATER)


def test_documents_cannot_be_changed_in_place():
    document = submit(MANAGER)

    with pytest.raises(FrozenInstanceError):
        document.status = DocumentStatus.APPROVED


@pytest.mark.parametrize(
    "changes",
    [{"size_bytes": 0}, {"sha256": "not-a-hash"}, {"storage_key": ""}, {"filename": ""}],
)
def test_invalid_stored_file_is_rejected(changes):
    fields = {
        "filename": "a.pdf",
        "content_type": "application/pdf",
        "size_bytes": 1,
        "sha256": "b" * 64,
        "storage_key": "key",
    }
    with pytest.raises(ValueError):
        StoredFile(**{**fields, **changes})


def test_naive_upload_time_is_rejected():
    with pytest.raises(ValueError):
        submit_document(
            MANAGER, uuid4(), FILE, "finance", FINANCE_ONLY, datetime(2026, 10, 12)
        )


# listing visibility (docs/decisions/0009 and the listing rule)

OTHER_MANAGER = Principal("user_other_manager", ActorRole.MANAGER, "finance")
HR_EMPLOYEE = Principal("user_hr", ActorRole.EMPLOYEE, "hr")

PENDING = submit(MANAGER)
REJECTED = PENDING.reject(SUPER_ADMIN, LATER)
APPROVED = PENDING.approve(SUPER_ADMIN, LATER)
APPROVED_FOR_OTHERS = PENDING.approve(
    SUPER_ADMIN, LATER, access_rules=(AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "hr"),)
)


@pytest.mark.parametrize(
    ("document", "principal", "listed"),
    [
        # Super Admin sees everything
        (PENDING, SUPER_ADMIN, True),
        (REJECTED, SUPER_ADMIN, True),
        (APPROVED_FOR_OTHERS, SUPER_ADMIN, True),
        # the uploading Manager sees their own pending and rejected uploads
        (PENDING, MANAGER, True),
        (REJECTED, MANAGER, True),
        # their approved upload only when the policy allows them
        (APPROVED, MANAGER, True),
        (APPROVED_FOR_OTHERS, MANAGER, False),
        # other Managers never see someone else's pending or rejected upload
        (PENDING, OTHER_MANAGER, False),
        (REJECTED, OTHER_MANAGER, False),
        (APPROVED, OTHER_MANAGER, True),
        # everyone else: approved and allowed by the policy only
        (PENDING, EMPLOYEE, False),
        (REJECTED, EMPLOYEE, False),
        (APPROVED, EMPLOYEE, True),
        (APPROVED, HR_EMPLOYEE, False),
        (APPROVED_FOR_OTHERS, HR_EMPLOYEE, True),
    ],
)
def test_listing_visibility(document, principal, listed):
    assert is_listed_for(document, principal) is listed
