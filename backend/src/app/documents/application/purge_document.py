from dataclasses import replace
from datetime import datetime
from uuid import UUID

from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_failure, record_success
from app.documents.application.ports import (
    DocumentRepository,
    DocumentStorage,
    PurgeLedger,
    PurgeLedgerEntry,
)
from app.documents.domain.deletion import PurgeError, PurgeState

PURGE_ACTION = "document.purge"
SYSTEM_ACTOR = "system:retention"


class PurgeVerificationFailed(Exception):
    pass


# the steps of a verified permanent deletion (docs/decisions/0020). Each
# runs in its own transaction, committed by the caller
# (infrastructure/purge_runner.py):
#   1. start_purge   marks the document in_progress: from this commit on the
#                    purge is irreversible and restore is refused
#   2. complete_purge deletes the file, verifies it is gone, records the
#                    ledger entry, deletes the row and audits success
#   3. fail_purge    on any error in 2: failed, with a safe error code and
#                    an audited failure; retried at the next daily run
# Rows are locked with SKIP LOCKED, so two workers never purge the same
# document; deleting an already missing file is not an error, so a retry
# after a crash completes the purge


# None when the document is gone, locked by another worker, active again or
# not due; otherwise the in_progress document
def start_purge(documents: DocumentRepository, document_id: UUID, now: datetime):
    document = documents.get_for_update_skip_locked(document_id)
    if document is None or document.deletion is None or not document.deletion.is_due(now):
        return None
    deletion = document.deletion
    started = replace(document, deletion=replace(
        deletion,
        purge_state=PurgeState.IN_PROGRESS,
        purge_started_at=deletion.purge_started_at or now,
        purge_attempts=deletion.purge_attempts + 1,
        last_purge_attempt_at=now,
        last_purge_error=None,
    ))
    documents.save(started)
    return started


# True when purged; False when another worker holds it or it is no longer
# in progress. Raises on storage, verification or ledger failure
def complete_purge(
    documents: DocumentRepository,
    storage: DocumentStorage,
    ledger: PurgeLedger,
    audit: AuditLog,
    document_id: UUID,
    actor_id: str,
    now: datetime,
) -> bool:
    document = documents.get_for_update_skip_locked(document_id)
    if document is None or document.deletion is None:
        return False
    if document.deletion.purge_state is not PurgeState.IN_PROGRESS:
        return False
    storage.delete(document.file.storage_key)
    if storage.exists(document.file.storage_key):
        raise PurgeVerificationFailed()
    ledger.append(PurgeLedgerEntry(
        document_id=document.id,
        storage_key=document.file.storage_key,
        purged_at=now,
        kind="early" if document.deletion.purge_requested_at else "retention",
    ))
    documents.delete(document_id)
    record_success(audit, actor_id, PURGE_ACTION, str(document_id))
    return True


def fail_purge(
    documents: DocumentRepository,
    audit: AuditLog,
    document_id: UUID,
    actor_id: str,
    error: PurgeError,
) -> None:
    document = documents.get_for_update(document_id)
    if document is None or document.deletion is None:
        return
    documents.save(replace(document, deletion=replace(
        document.deletion, purge_state=PurgeState.FAILED, last_purge_error=error
    )))
    record_failure(audit, actor_id, PURGE_ACTION, str(document_id))
