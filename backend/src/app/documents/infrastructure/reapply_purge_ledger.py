"""Operator command: apply recorded purges again after a backup restore.

A backup taken before a purge still holds the document's row and file.
After restoring one, run this BEFORE starting the backend for users or
indexing anything, so purged documents never reappear (docs/decisions/0020).

Dry run by default: it lists what would be removed. Add --apply to remove.

Usage (from backend/, with DATABASE_URL and DOCUMENT_STORAGE_DIR set):
    python -m app.documents.infrastructure.reapply_purge_ledger --ledger-dir <folder> [--apply]
"""
import argparse
import sys
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from app.audit.adapters.outbound.persistence.audit_log import SqlAlchemyAuditLog
from app.audit.application.record_event import record_success
from app.documents.adapters.outbound.ledger.local_ledger import LocalPurgeLedger
from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
)
from app.documents.application.ports import DocumentStorage, PurgeLedger
from app.documents.application.purge_document import PURGE_ACTION
from app.documents.infrastructure.dependencies import build_document_storage
from app.shared.infrastructure.config import get_database_url
from app.shared.infrastructure.database import create_database_engine, create_session_factory

REAPPLY_ACTOR = "system:ledger-reapply"


# removes every ledger entry's row and file that a restore brought back.
# Each document is its own transaction; the file is deleted first, so a
# crash leaves nothing reachable that a rerun would not finish. Returns the
# ids that were (or, in a dry run, would be) removed
def reapply(
    session_factory: sessionmaker[Session],
    storage: DocumentStorage,
    ledger: PurgeLedger,
    apply: bool,
) -> list[str]:
    removed = []
    for entry in ledger.entries():
        with session_factory() as session:
            documents = SqlAlchemyDocumentRepository(session)
            document = documents.get_for_update(entry.document_id)
            file_back = storage.exists(entry.storage_key)
            if document is None and not file_back:
                continue
            removed.append(str(entry.document_id))
            if not apply:
                continue
            storage.delete(entry.storage_key)
            if document is not None:
                documents.delete(entry.document_id)
            record_success(SqlAlchemyAuditLog(session), REAPPLY_ACTOR, PURGE_ACTION, str(entry.document_id))
            session.commit()
    return removed


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.documents.infrastructure.reapply_purge_ledger")
    parser.add_argument("--ledger-dir", required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    engine = create_database_engine(get_database_url())
    try:
        ids = reapply(
            create_session_factory(engine), build_document_storage(),
            LocalPurgeLedger(Path(args.ledger_dir)), args.apply,
        )
    finally:
        engine.dispose()
    verb = "Removed" if args.apply else "Would remove"
    print(f"{verb} {len(ids)} purged document(s) that the restore brought back")
    for document_id in ids:
        print(f"  {document_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
