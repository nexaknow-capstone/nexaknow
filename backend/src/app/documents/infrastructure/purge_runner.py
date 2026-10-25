import logging
from datetime import UTC, datetime
from enum import Enum
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.audit.adapters.outbound.persistence.audit_log import SqlAlchemyAuditLog
from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
)
from app.documents.application.ports import (
    DocumentStorage,
    PurgeLedger,
    PurgeLedgerUnavailable,
)
from app.documents.application.purge_document import (
    SYSTEM_ACTOR,
    PurgeVerificationFailed,
    complete_purge,
    fail_purge,
    start_purge,
)
from app.documents.domain.deletion import INTERRUPTED_AFTER, PurgeError

logger = logging.getLogger(__name__)


class PurgeOutcome(Enum):
    PURGED = "purged"
    FAILED = "failed"
    # not due, active again, or another worker holds it
    SKIPPED = "skipped"


# one purge in its three transactions (application/purge_document.py).
# PURGED is returned only after the file is verified gone, the ledger entry
# is recorded and the row deletion is committed (docs/decisions/0020)
def run_purge(
    session_factory: sessionmaker[Session],
    storage: DocumentStorage,
    ledger: PurgeLedger,
    document_id: UUID,
    actor_id: str,
) -> PurgeOutcome:
    now = datetime.now(UTC)
    with session_factory() as session:
        started = start_purge(SqlAlchemyDocumentRepository(session), document_id, now)
        if started is None:
            return PurgeOutcome.SKIPPED
        session.commit()

    try:
        with session_factory() as session:
            purged = complete_purge(
                SqlAlchemyDocumentRepository(session), storage, ledger,
                SqlAlchemyAuditLog(session), document_id, actor_id, now,
            )
            if not purged:
                return PurgeOutcome.SKIPPED
            session.commit()
        return PurgeOutcome.PURGED
    except PurgeVerificationFailed:
        error = PurgeError.VERIFICATION_FAILED
    except PurgeLedgerUnavailable:
        error = PurgeError.LEDGER_UNAVAILABLE
    except OSError:
        error = PurgeError.STORAGE_UNAVAILABLE
    except SQLAlchemyError:
        error = PurgeError.DATABASE_ERROR
    # full details stay in the internal log; the UI shows only the code
    logger.warning("purge of %s failed: %s", document_id, error.value, exc_info=True)
    try:
        with session_factory() as session:
            fail_purge(
                SqlAlchemyDocumentRepository(session), SqlAlchemyAuditLog(session),
                document_id, actor_id, error,
            )
            session.commit()
    except SQLAlchemyError:
        # the database itself is unavailable: the document stays in_progress
        # and is resumed as interrupted after 30 minutes
        logger.error("recording the failed purge of %s also failed", document_id, exc_info=True)
    return PurgeOutcome.FAILED


# every due purge: overdue, ordered early, failed, or interrupted
def run_due_purges(
    session_factory: sessionmaker[Session],
    storage: DocumentStorage,
    ledger: PurgeLedger,
    actor_id: str = SYSTEM_ACTOR,
) -> dict[UUID, PurgeOutcome]:
    now = datetime.now(UTC)
    with session_factory() as session:
        due = SqlAlchemyDocumentRepository(session).list_purge_due(now, now - INTERRUPTED_AFTER)
    return {
        document_id: run_purge(session_factory, storage, ledger, document_id, actor_id)
        for document_id in due
    }
