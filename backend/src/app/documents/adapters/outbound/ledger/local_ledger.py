import json
from datetime import datetime
from pathlib import Path
from uuid import UUID

from app.documents.application.ports import PurgeLedgerEntry, PurgeLedgerUnavailable


# implements the PurgeLedger port with one JSON file per purged document,
# for development and tests (docs/decisions/0020). Files are created
# exclusively and never rewritten, so an entry cannot be overwritten; a
# retry that finds the same entry treats it as already recorded. The folder
# must be outside the backed-up documents volume. Production uses a
# separate, non-expiring S3 bucket (adapter pending)
class LocalPurgeLedger:
    def __init__(self, root: Path):
        self._root = root

    def append(self, entry: PurgeLedgerEntry) -> None:
        content = json.dumps({
            "document_id": str(entry.document_id),
            "storage_key": entry.storage_key,
            "purged_at": entry.purged_at.isoformat(),
            "kind": entry.kind,
        }, sort_keys=True)
        try:
            self._root.mkdir(mode=0o700, parents=True, exist_ok=True)
            path = self._root / f"{entry.document_id}.json"
            try:
                with path.open("x", encoding="utf-8") as file:
                    file.write(content)
            except FileExistsError:
                existing = json.loads(path.read_text(encoding="utf-8"))
                if (existing["document_id"], existing["storage_key"]) != (
                    str(entry.document_id), entry.storage_key
                ):
                    raise PurgeLedgerUnavailable("conflicting ledger entry") from None
        except OSError as error:
            raise PurgeLedgerUnavailable(type(error).__name__) from None

    def entries(self) -> list[PurgeLedgerEntry]:
        if not self._root.exists():
            return []
        result = []
        for path in sorted(self._root.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            result.append(PurgeLedgerEntry(
                document_id=UUID(data["document_id"]),
                storage_key=data["storage_key"],
                purged_at=datetime.fromisoformat(data["purged_at"]),
                kind=data["kind"],
            ))
        return result


# no ledger configured: purges fail closed (ledger_unavailable) and retry
class NoPurgeLedger:
    def append(self, entry: PurgeLedgerEntry) -> None:
        raise PurgeLedgerUnavailable("DOCUMENT_PURGE_LEDGER_DIR is not set")

    def entries(self) -> list[PurgeLedgerEntry]:
        return []
