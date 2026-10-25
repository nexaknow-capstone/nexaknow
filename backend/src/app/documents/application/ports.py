from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Protocol
from uuid import UUID

from app.documents.domain.access_policy import Principal
from app.documents.domain.deletion import DeletionRequest
from app.documents.domain.documents import Document


# list_for must apply the same visibility as domain is_listed_for, in the
# query itself, so restricted documents never leave storage
class DocumentRepository(Protocol):
    def save(self, document: Document) -> None: ...

    def get(self, document_id: UUID) -> Document | None: ...

    # get, and hold the document until the transaction ends, so two
    # concurrent reviews cannot both see it pending (docs/decisions/0017)
    def get_for_update(self, document_id: UUID) -> Document | None: ...

    # like get_for_update, but returns None at once if another transaction
    # holds the row, so two purge workers never block or both proceed
    def get_for_update_skip_locked(self, document_id: UUID) -> Document | None: ...

    # removes the row; its access rules and deletion requests go with it
    # (database cascade). Only the verified purge calls it (0020)
    def delete(self, document_id: UUID) -> None: ...

    # soft-deleted documents, newest deletion first (Super Admin view)
    def list_deleted(self) -> list[Document]: ...

    # ids of soft-deleted documents whose purge is due (0020): scheduled
    # and past purge_after or ordered early, failed, or interrupted
    def list_purge_due(self, now: datetime, interrupted_before: datetime) -> list[UUID]: ...

    def list_for(self, principal: Principal) -> list[Document]: ...


# stores original files under keys the storage generates, never under the
# uploaded filename; delete exists only to clean up after a failed upload
class DocumentStorage(Protocol):
    def put(self, content: bytes) -> str: ...

    def get(self, storage_key: str) -> bytes: ...

    # verification for the purge: True while any copy of the file remains
    def exists(self, storage_key: str) -> bool: ...

    def delete(self, storage_key: str) -> None: ...


class ScanVerdict(Enum):
    CLEAN = "clean"
    INFECTED = "infected"
    ERROR = "error"


# a specialized malware provider behind an abstraction (decision 109);
# adapters report their own failures as ERROR so callers can fail closed
class MalwareScanner(Protocol):
    def scan(self, content: bytes) -> ScanVerdict: ...


# what Documents needs to know about other users: their department, to
# check a Manager's USER rules. Implemented later through Identity's
# application layer; None means the user is unknown
class UserDirectory(Protocol):
    def department_of(self, user_id: str) -> str | None: ...


# Manager deletion requests (docs/decisions/0020)
class DeletionRequestRepository(Protocol):
    def add(self, request: DeletionRequest) -> None: ...

    def save(self, request: DeletionRequest) -> None: ...

    def get_for_update(self, request_id: UUID) -> DeletionRequest | None: ...

    def pending_for(self, document_id: UUID) -> DeletionRequest | None: ...

    def list_pending(self) -> list[DeletionRequest]: ...

    def list_by_requester(self, user_id: str) -> list[DeletionRequest]: ...


# one entry per purged document: the id and internal storage key, never the
# filename or reasons (0020, approved 33). Kept outside restorable backups
# so purges can be applied again after a restore
@dataclass(frozen=True)
class PurgeLedgerEntry:
    document_id: UUID
    storage_key: str
    purged_at: datetime
    kind: str  # retention or early


class PurgeLedgerUnavailable(Exception):
    pass


# append-only; raises PurgeLedgerUnavailable when the entry cannot be
# recorded, so the purge fails and is retried instead of reporting success
class PurgeLedger(Protocol):
    def append(self, entry: PurgeLedgerEntry) -> None: ...

    def entries(self) -> list[PurgeLedgerEntry]: ...
