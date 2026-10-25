from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.documents.adapters.inbound import lifecycle_api
from app.documents.adapters.inbound.lifecycle_api import get_ledger_builder, get_storage_builder
from app.documents.adapters.outbound.ledger.local_ledger import LocalPurgeLedger, NoPurgeLedger
from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDeletionRequestRepository,
    SqlAlchemyDocumentRepository,
)
from app.documents.adapters.outbound.persistence.models import (
    DeletionRequestRecord,
    DocumentAccessRuleRecord,
)
from app.documents.adapters.outbound.storage.local_storage import LocalDocumentStorage
from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
)
from app.documents.domain.deletion import DeletionSource, PurgeState
from app.documents.domain.documents import StoredFile, submit_document
from app.documents.infrastructure.purge_runner import PurgeOutcome, run_due_purges
from app.documents.infrastructure.purge_worker import next_run_after
from app.main import app
from app.shared.infrastructure.database import create_session_factory

# fixtures client and sign_in_as come from tests/conftest.py: the real app on
# the test PostgreSQL with only Clerk verification replaced. Seeded users:
# user_admin (Super Admin, it), user_manager (Manager, finance),
# user_employee (Employee, finance), user_other (Employee, hr). Storage is
# a real LocalDocumentStorage and the ledger a LocalPurgeLedger, both in
# temporary folders (docs/decisions/0020)

ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
MANAGER = Principal("user_manager", ActorRole.MANAGER, "finance")
FINANCE = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "finance")
HR = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "hr")
CONTENT = b"%PDF-1.7 synthetic NexaKnow document"
START = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
def storage(tmp_path):
    return LocalDocumentStorage(tmp_path / "documents")


@pytest.fixture
def ledger_dir(tmp_path):
    return tmp_path / "ledger"


@pytest.fixture(autouse=True)
def services(client, storage, ledger_dir):
    lifecycle_api.REQUEST_LIMITER._hits.clear()
    app.dependency_overrides[get_storage_builder] = lambda: lambda: storage
    app.dependency_overrides[get_ledger_builder] = lambda: lambda: LocalPurgeLedger(ledger_dir)


@pytest.fixture
def seed(migrated_engine, storage):
    def make(uploader=ADMIN, rules=(FINANCE,), department="finance", minute=0):
        key = storage.put(CONTENT)
        file = StoredFile(f"doc-{minute}.pdf", "application/pdf", len(CONTENT), "a" * 64, key)
        document = submit_document(
            uploader, uuid4(), file, department, tuple(rules), START + timedelta(minutes=minute)
        )
        with Session(migrated_engine) as session:
            SqlAlchemyDocumentRepository(session).save(document)
            session.commit()
        return document

    return make


def stored(engine, document_id):
    with Session(engine) as session:
        return SqlAlchemyDocumentRepository(session).get(document_id)


def events(engine, action_prefix="document."):
    with Session(engine) as session:
        return sorted(
            (e.actor_id, e.action, e.outcome, e.target_id)
            for e in session.scalars(select(AuditEventRecord))
            if e.action.startswith(action_prefix)
        )


def listed(client, sign_in_as, user):
    sign_in_as(user)
    return {d["id"]: d for d in client.get("/documents").json()}


def delete(client, document_id, reason="Outdated"):
    return client.request("DELETE", f"/documents/{document_id}", json={"reason": reason})


# ----- download ---------------------------------------------------------


def test_a_permitted_user_downloads_the_original_and_it_is_audited(
    client, sign_in_as, seed, migrated_engine
):
    document = seed()
    sign_in_as("user_employee")

    response = client.get(f"/documents/{document.id}/content")

    assert response.status_code == 200
    assert response.content == CONTENT
    assert response.headers["Content-Type"] == "application/pdf"
    assert response.headers["Content-Disposition"] == 'attachment; filename="doc-0.pdf"'
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Cache-Control"] == "no-store"
    assert events(migrated_engine) == [
        ("user_employee", "document.download", "success", str(document.id))
    ]


# the listing rule decides: other departments, pending uploads and unknown
# ids all answer the same 404, and each refusal is audited
@pytest.mark.parametrize("case", ["other_department", "pending", "unknown"])
def test_documents_the_caller_cannot_see_cannot_be_downloaded(
    client, sign_in_as, seed, migrated_engine, case
):
    target = {
        "other_department": lambda: seed().id,
        "pending": lambda: seed(uploader=MANAGER).id,
        "unknown": uuid4,
    }[case]()
    sign_in_as("user_other" if case == "other_department" else "user_employee")

    response = client.get(f"/documents/{target}/content")

    assert response.status_code == 404
    assert response.json() == {"detail": "Document not found"}
    assert [e[1:3] for e in events(migrated_engine)] == [("document.download", "denied")]


# ----- soft delete and restore ----------------------------------------


def test_super_admin_soft_deletes_and_the_document_disappears_at_once(
    client, sign_in_as, seed, migrated_engine
):
    document = seed()
    assert str(document.id) in listed(client, sign_in_as, "user_employee")
    sign_in_as("user_admin")

    response = delete(client, document.id, "  Superseded by Q4  ")

    assert response.status_code == 200
    for user in ("user_employee", "user_manager", "user_admin"):
        assert str(document.id) not in listed(client, sign_in_as, user)
    sign_in_as("user_employee")
    assert client.get(f"/documents/{document.id}/content").status_code == 404
    deletion = stored(migrated_engine, document.id).deletion
    assert deletion.reason == "Superseded by Q4"
    assert deletion.purge_after - deletion.deleted_at == timedelta(days=30)
    assert ("user_admin", "document.delete", "success", str(document.id)) in events(migrated_engine)


@pytest.mark.parametrize("caller", ["user_manager", "user_employee"])
def test_only_a_super_admin_soft_deletes_and_refusals_are_audited(
    client, sign_in_as, seed, migrated_engine, caller
):
    document = seed()
    sign_in_as(caller)

    response = delete(client, document.id)

    assert response.status_code == 403
    assert stored(migrated_engine, document.id).deletion is None
    assert events(migrated_engine) == [(caller, "document.delete", "denied", str(document.id))]


@pytest.mark.parametrize("reason", ["", "   ", "x" * 501])
def test_a_direct_deletion_needs_a_reason(client, sign_in_as, seed, migrated_engine, reason):
    document = seed()
    sign_in_as("user_admin")

    assert delete(client, document.id, reason).status_code == 422
    assert stored(migrated_engine, document.id).deletion is None


def test_a_document_is_deleted_once(client, sign_in_as, seed):
    document = seed()
    sign_in_as("user_admin")
    delete(client, document.id)

    assert delete(client, document.id).status_code == 409


def test_restore_returns_the_same_status_and_rules(client, sign_in_as, seed, migrated_engine):
    document = seed(rules=(FINANCE, AccessRule(RuleEffect.DENY, SubjectType.USER, "user_x")))
    sign_in_as("user_admin")
    delete(client, document.id)

    response = client.post(f"/documents/{document.id}/restore")

    assert response.status_code == 200
    assert stored(migrated_engine, document.id) == document
    assert str(document.id) in listed(client, sign_in_as, "user_employee")
    assert ("user_admin", "document.restore", "success", str(document.id)) in events(migrated_engine)


def test_only_a_super_admin_restores_and_sees_deleted_documents(client, sign_in_as, seed):
    document = seed()
    sign_in_as("user_admin")
    delete(client, document.id)
    deleted = client.get("/documents/deleted").json()
    assert [d["id"] for d in deleted] == [str(document.id)]
    assert deleted[0]["purge_state"] == "scheduled"
    assert deleted[0]["last_purge_error"] is None

    sign_in_as("user_manager")
    assert client.post(f"/documents/{document.id}/restore").status_code == 403
    assert client.get("/documents/deleted").status_code == 403


# ----- Manager deletion requests ---------------------------------------


def request(client, document_id, reason="Out of date"):
    return client.post(f"/documents/{document_id}/deletion-requests", json={"reason": reason})


def test_a_manager_requests_deletion_and_the_document_stays_available(
    client, sign_in_as, seed, migrated_engine
):
    # uploaded by the Super Admin, owned by finance: any finance Manager may ask
    document = seed()
    sign_in_as("user_manager")

    response = request(client, document.id, "  Replaced by the 2027 budget ")

    assert response.status_code == 201
    body = response.json()
    assert (body["status"], body["filename"]) == ("pending", "doc-0.pdf")
    assert body["reason"] is None  # only Super Admins see reasons
    assert stored(migrated_engine, document.id).deletion is None
    assert listed(client, sign_in_as, "user_employee")[str(document.id)]["deletion_request"] is None
    manager_view = listed(client, sign_in_as, "user_manager")[str(document.id)]["deletion_request"]
    assert manager_view["mine"] is True
    sign_in_as("user_admin")
    pending = client.get("/documents/deletion-requests").json()
    assert [(r["reason"], r["requested_by"]) for r in pending] == [
        ("Replaced by the 2027 budget", "user_manager")
    ]


# another department's document, or one the Manager cannot see, answers
# like an unknown id, so its existence is not revealed
@pytest.mark.parametrize("case", ["other_department", "invisible", "unknown"])
def test_a_manager_cannot_request_outside_what_they_may_see(
    client, sign_in_as, seed, migrated_engine, case
):
    target = {
        "other_department": lambda: seed(rules=(HR,), department="hr").id,
        "invisible": lambda: seed(rules=(HR,)).id,  # finance-owned, finance not allowed
        "unknown": uuid4,
    }[case]()
    sign_in_as("user_manager")

    response = request(client, target)

    assert response.status_code == 404
    assert events(migrated_engine) == [
        ("user_manager", "document.request_deletion", "denied", str(target))
    ]


@pytest.mark.parametrize("caller", ["user_employee", "user_admin"])
def test_only_managers_request_deletion(client, sign_in_as, seed, caller):
    document = seed()
    sign_in_as(caller)

    assert request(client, document.id).status_code == 403


def test_a_request_needs_a_reason_and_only_one_may_be_pending(client, sign_in_as, seed):
    document = seed()
    sign_in_as("user_manager")

    assert request(client, document.id, "  ").status_code == 422
    assert request(client, document.id).status_code == 201
    assert request(client, document.id).status_code == 409


def test_managers_are_limited_to_5_requests_per_15_minutes(client, sign_in_as, seed):
    documents = [seed(minute=i) for i in range(6)]
    sign_in_as("user_manager")

    codes = [request(client, d.id).status_code for d in documents]

    assert codes == [201, 201, 201, 201, 201, 429]


def test_only_the_requester_cancels_their_pending_request(client, sign_in_as, seed, migrated_engine):
    document = seed()
    sign_in_as("user_manager")
    request_id = request(client, document.id).json()["id"]

    sign_in_as("user_admin")
    assert client.post(f"/documents/deletion-requests/{request_id}/cancel").status_code == 404
    sign_in_as("user_manager")
    response = client.post(f"/documents/deletion-requests/{request_id}/cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    assert client.post(f"/documents/deletion-requests/{request_id}/cancel").status_code == 409


def test_approving_a_request_soft_deletes_the_document(client, sign_in_as, seed, migrated_engine):
    document = seed()
    sign_in_as("user_manager")
    request_id = request(client, document.id).json()["id"]
    sign_in_as("user_admin")

    response = client.post(f"/documents/deletion-requests/{request_id}/approve")

    assert response.status_code == 200
    assert stored(migrated_engine, document.id).deletion.source.value == "request"
    assert ("user_admin", "document.approve_deletion_request", "success", str(document.id)) in events(
        migrated_engine
    )
    sign_in_as("user_manager")
    mine = client.get("/documents/deletion-requests").json()
    # the Manager sees status and date; no longer the name of a deleted document
    assert [(r["status"], r["filename"]) for r in mine] == [("approved", None)]


def test_rejecting_a_request_leaves_the_document(client, sign_in_as, seed, migrated_engine):
    document = seed()
    sign_in_as("user_manager")
    request_id = request(client, document.id).json()["id"]
    sign_in_as("user_admin")

    assert client.post(f"/documents/deletion-requests/{request_id}/reject").json()["status"] == "rejected"
    assert stored(migrated_engine, document.id).deletion is None


def test_a_direct_deletion_closes_a_pending_request_as_direct_delete(
    client, sign_in_as, seed, migrated_engine
):
    document = seed()
    sign_in_as("user_manager")
    request(client, document.id)
    sign_in_as("user_admin")

    delete(client, document.id)

    with Session(migrated_engine) as session:
        record = session.scalars(select(DeletionRequestRecord)).one()
    assert (record.status, record.resolution, record.decided_by) == (
        "approved", "direct_delete", "user_admin"
    )
    # the audit trail tells the direct deletion from an explicit approval
    actions = [e[1] for e in events(migrated_engine) if e[0] == "user_admin"]
    assert actions == ["document.delete"]


# ----- permanent deletion ----------------------------------------------


def purge(client, document_id, reason="Legal hold released"):
    return client.post(f"/documents/{document_id}/purge", json={"reason": reason})


def test_early_purge_reports_success_only_after_verified_deletion(
    client, sign_in_as, seed, migrated_engine, storage, ledger_dir
):
    document = seed()
    sign_in_as("user_admin")
    delete(client, document.id)

    response = purge(client, document.id)

    assert response.status_code == 200
    assert response.json() == {"document_id": str(document.id), "status": "purged"}
    assert stored(migrated_engine, document.id) is None
    assert not storage.exists(document.file.storage_key)
    entries = LocalPurgeLedger(ledger_dir).entries()
    assert [(e.document_id, e.storage_key, e.kind) for e in entries] == [
        (document.id, document.file.storage_key, "early")
    ]
    with Session(migrated_engine) as session:
        assert session.scalars(
            select(DocumentAccessRuleRecord).where(DocumentAccessRuleRecord.document_id == document.id)
        ).all() == []
    trail = events(migrated_engine)
    assert ("user_admin", "document.request_purge", "success", str(document.id)) in trail
    assert ("user_admin", "document.purge", "success", str(document.id)) in trail


def test_purge_is_only_for_soft_deleted_documents_and_super_admins(client, sign_in_as, seed):
    document = seed()
    sign_in_as("user_admin")
    assert purge(client, document.id).status_code == 409
    delete(client, document.id)
    sign_in_as("user_manager")
    assert purge(client, document.id).status_code == 403
    sign_in_as("user_admin")
    assert purge(client, document.id, "   ").status_code == 422


# without a ledger the purge fails closed: 202, recorded as failed with a
# safe code, no longer restorable, and completed by the next run
def test_a_failed_purge_is_recorded_retried_and_never_reported_as_success(
    client, sign_in_as, seed, migrated_engine, storage, ledger_dir
):
    document = seed()
    sign_in_as("user_admin")
    delete(client, document.id)
    app.dependency_overrides[get_ledger_builder] = lambda: NoPurgeLedger

    response = purge(client, document.id)

    assert response.status_code == 202
    assert response.json()["status"] == "failed"
    deletion = stored(migrated_engine, document.id).deletion
    assert (deletion.purge_state, deletion.last_purge_error.value, deletion.purge_attempts) == (
        PurgeState.FAILED, "ledger_unavailable", 1
    )
    view = client.get("/documents/deleted").json()[0]
    assert (view["purge_state"], view["last_purge_error"]) == ("failed", "ledger_unavailable")
    assert client.post(f"/documents/{document.id}/restore").status_code == 409
    assert ("user_admin", "document.purge", "failed", str(document.id)) in events(migrated_engine)

    # the next run, with the ledger available, completes it even though the
    # file was already deleted by the first attempt
    outcomes = run_due_purges(
        create_session_factory(migrated_engine), storage, LocalPurgeLedger(ledger_dir)
    )

    assert outcomes == {document.id: PurgeOutcome.PURGED}
    assert stored(migrated_engine, document.id) is None
    assert ("system:retention", "document.purge", "success", str(document.id)) in events(migrated_engine)


def test_the_daily_run_purges_only_what_is_due(migrated_engine, storage, ledger_dir, seed):
    overdue, fresh = seed(minute=1), seed(minute=2)
    factory = create_session_factory(migrated_engine)
    with factory() as session:
        repository = SqlAlchemyDocumentRepository(session)
        now = datetime.now(UTC)
        for document, deleted_at in ((overdue, now - timedelta(days=31)), (fresh, now)):
            repository.save(document.soft_delete(
                ADMIN, deleted_at, timedelta(days=30), DeletionSource.DIRECT, "Old",
            ))
        session.commit()

    outcomes = run_due_purges(factory, storage, LocalPurgeLedger(ledger_dir))

    assert outcomes == {overdue.id: PurgeOutcome.PURGED}
    assert stored(migrated_engine, fresh.id).deletion is not None


def test_an_interrupted_purge_is_resumed_after_30_minutes(migrated_engine, storage, ledger_dir, seed):
    document = seed()
    factory = create_session_factory(migrated_engine)
    now = datetime.now(UTC)
    with factory() as session:
        repository = SqlAlchemyDocumentRepository(session)
        soft = document.soft_delete(
            ADMIN, now, timedelta(days=30),
            DeletionSource.DIRECT,
            "Old",
        )
        repository.save(replace(soft, deletion=replace(
            soft.deletion, purge_state=PurgeState.IN_PROGRESS, purge_started_at=now - timedelta(hours=1),
            last_purge_attempt_at=now - timedelta(minutes=31), purge_attempts=1,
        )))
        session.commit()

    assert run_due_purges(factory, storage, LocalPurgeLedger(ledger_dir)) == {
        document.id: PurgeOutcome.PURGED
    }


def test_next_daily_run_is_today_or_tomorrow_at_15_utc():
    before = datetime(2026, 10, 25, 14, 59, tzinfo=UTC)
    after = datetime(2026, 10, 25, 15, 0, tzinfo=UTC)

    assert next_run_after(before, 15, 0) == datetime(2026, 10, 25, 15, 0, tzinfo=UTC)
    assert next_run_after(after, 15, 0) == datetime(2026, 10, 26, 15, 0, tzinfo=UTC)


def test_requests_are_removed_with_their_purged_document(client, sign_in_as, seed, migrated_engine):
    document = seed()
    sign_in_as("user_manager")
    request_id = request(client, document.id).json()["id"]
    sign_in_as("user_admin")
    client.post(f"/documents/deletion-requests/{request_id}/approve")

    assert purge(client, document.id).status_code == 200

    with Session(migrated_engine) as session:
        assert SqlAlchemyDeletionRequestRepository(session).list_by_requester("user_manager") == []


# a backup restored after a purge brings the row and file back; reapplying
# the ledger removes them again before anyone can see them (0020)
def test_reapplying_the_ledger_removes_documents_a_restore_brought_back(
    client, sign_in_as, seed, migrated_engine, storage, ledger_dir
):
    from app.documents.infrastructure.reapply_purge_ledger import reapply

    document = seed()
    sign_in_as("user_admin")
    delete(client, document.id)
    assert purge(client, document.id).status_code == 200
    # simulate restoring an older backup: the active row and the file return
    with Session(migrated_engine) as session:
        SqlAlchemyDocumentRepository(session).save(document)
        session.commit()
    (storage._root / document.file.storage_key).write_bytes(CONTENT)
    factory = create_session_factory(migrated_engine)
    ledger = LocalPurgeLedger(ledger_dir)

    assert reapply(factory, storage, ledger, apply=False) == [str(document.id)]
    assert stored(migrated_engine, document.id) is not None

    assert reapply(factory, storage, ledger, apply=True) == [str(document.id)]
    assert stored(migrated_engine, document.id) is None
    assert not storage.exists(document.file.storage_key)
    assert ("system:ledger-reapply", "document.purge", "success", str(document.id)) in events(migrated_engine)
    assert reapply(factory, storage, ledger, apply=True) == []
