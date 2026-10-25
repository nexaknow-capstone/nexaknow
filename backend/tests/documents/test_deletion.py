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
from app.documents.domain.deletion import (
    INTERRUPTED_AFTER,
    DeletionNotAllowed,
    DeletionRequest,
    DeletionSource,
    InvalidDeletionTransition,
    InvalidReason,
    PurgeState,
    RequestResolution,
    RequestStatus,
    check_reason,
)
from app.documents.domain.documents import (
    DocumentStatus,
    InvalidDocumentTransition,
    StoredFile,
    is_listed_for,
    submit_document,
)

ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
MANAGER = Principal("user_manager", ActorRole.MANAGER, "finance")
EMPLOYEE = Principal("user_employee", ActorRole.EMPLOYEE, "finance")
FINANCE = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "finance")
NOW = datetime(2026, 10, 25, 9, 0, tzinfo=UTC)
RETENTION = timedelta(days=30)


def document(uploader=MANAGER):
    file = StoredFile("budget.pdf", "application/pdf", 10, "a" * 64, uuid4().hex)
    return submit_document(uploader, uuid4(), file, "finance", (FINANCE,), NOW)


def approved():
    return document().approve(ADMIN, NOW)


def deleted(doc=None):
    return (doc or approved()).soft_delete(ADMIN, NOW, RETENTION, DeletionSource.DIRECT, "Outdated")


# soft delete


@pytest.mark.parametrize("make", [document, approved, lambda: document().reject(ADMIN, NOW)])
def test_super_admin_soft_deletes_in_any_approval_status(make):
    original = make()

    result = original.soft_delete(ADMIN, NOW, RETENTION, DeletionSource.DIRECT, "  Duplicate ")

    assert result.deletion.reason == "Duplicate"
    assert result.deletion.purge_after == NOW + RETENTION
    assert result.deletion.purge_state is PurgeState.SCHEDULED
    # nothing else changes, so a restore returns exactly what was there
    assert (result.status, result.access_rules, result.reviewed_by) == (
        original.status, original.access_rules, original.reviewed_by
    )


@pytest.mark.parametrize("actor", [MANAGER, EMPLOYEE])
def test_only_a_super_admin_soft_deletes(actor):
    with pytest.raises(DeletionNotAllowed):
        approved().soft_delete(actor, NOW, RETENTION, DeletionSource.DIRECT, "x")


@pytest.mark.parametrize("reason", ["", "   ", "x" * 501])
def test_a_direct_deletion_needs_a_reason_of_at_most_500(reason):
    with pytest.raises(InvalidReason):
        approved().soft_delete(ADMIN, NOW, RETENTION, DeletionSource.DIRECT, reason)


def test_a_document_is_deleted_only_once():
    with pytest.raises(InvalidDeletionTransition):
        deleted().soft_delete(ADMIN, NOW, RETENTION, DeletionSource.DIRECT, "again")


# soft-deleted documents leave every listing at once, for every role
@pytest.mark.parametrize("principal", [ADMIN, MANAGER, EMPLOYEE])
def test_deleted_documents_are_never_listed(principal):
    assert is_listed_for(approved(), principal)

    assert not is_listed_for(deleted(), principal)


def test_a_deleted_pending_document_cannot_be_reviewed():
    with pytest.raises(InvalidDocumentTransition):
        deleted(document()).approve(ADMIN, NOW)


# restore


def test_restore_returns_the_same_status_review_and_rules():
    original = approved()

    restored = deleted(original).restore(ADMIN)

    assert restored == original


def test_restore_cancels_an_early_purge_that_has_not_started():
    ordered = deleted().request_early_purge(ADMIN, NOW, "Legal request")

    assert ordered.restore(ADMIN).deletion is None


@pytest.mark.parametrize("state", [PurgeState.IN_PROGRESS, PurgeState.FAILED])
def test_restore_is_refused_once_the_purge_has_started(state):
    from dataclasses import replace

    doc = deleted()
    started = replace(doc, deletion=replace(doc.deletion, purge_state=state, purge_started_at=NOW))

    with pytest.raises(InvalidDeletionTransition):
        started.restore(ADMIN)


def test_only_a_super_admin_restores():
    with pytest.raises(DeletionNotAllowed):
        deleted().restore(MANAGER)


# early purge


def test_early_purge_needs_a_soft_deleted_document_and_a_reason():
    with pytest.raises(InvalidDeletionTransition):
        approved().request_early_purge(ADMIN, NOW, "reason")
    with pytest.raises(InvalidReason):
        deleted().request_early_purge(ADMIN, NOW, "  ")


# due for the worker


def test_purge_is_due_after_the_retention_or_when_ordered_early():
    doc = deleted()

    assert not doc.deletion.is_due(NOW)
    assert doc.deletion.is_due(NOW + RETENTION)
    assert doc.request_early_purge(ADMIN, NOW, "x").deletion.is_due(NOW)


def test_an_in_progress_purge_is_resumed_only_after_30_minutes():
    from dataclasses import replace

    doc = deleted()
    running = replace(doc.deletion, purge_state=PurgeState.IN_PROGRESS,
                      purge_started_at=NOW, last_purge_attempt_at=NOW)

    assert not running.is_due(NOW + INTERRUPTED_AFTER - timedelta(seconds=1))
    assert running.is_due(NOW + INTERRUPTED_AFTER)


# requests


def test_a_request_is_closed_once():
    request = DeletionRequest(uuid4(), uuid4(), "user_manager", NOW, "Outdated")

    closed = request.close(RequestStatus.APPROVED, "user_admin", NOW, RequestResolution.DIRECT_DELETE)

    assert (closed.status, closed.resolution, closed.decided_by) == (
        RequestStatus.APPROVED, RequestResolution.DIRECT_DELETE, "user_admin"
    )
    with pytest.raises(InvalidDeletionTransition):
        closed.close(RequestStatus.CANCELLED, "user_manager", NOW)


def test_reasons_are_trimmed():
    assert check_reason("  Duplicate of Q3 report ") == "Duplicate of Q3 report"


def test_approved_status_is_part_of_the_domain():
    assert DocumentStatus.APPROVED.value == "approved"
