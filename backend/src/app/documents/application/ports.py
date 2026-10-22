from enum import Enum
from typing import Protocol
from uuid import UUID

from app.documents.domain.access_policy import Principal
from app.documents.domain.documents import Document


# list_for must apply the same visibility as domain is_listed_for, in the
# query itself, so restricted documents never leave storage
class DocumentRepository(Protocol):
    def save(self, document: Document) -> None: ...

    def get(self, document_id: UUID) -> Document | None: ...

    # get, and hold the document until the transaction ends, so two
    # concurrent reviews cannot both see it pending (docs/decisions/0017)
    def get_for_update(self, document_id: UUID) -> Document | None: ...

    def list_for(self, principal: Principal) -> list[Document]: ...


# stores original files under keys the storage generates, never under the
# uploaded filename; delete exists only to clean up after a failed upload
class DocumentStorage(Protocol):
    def put(self, content: bytes) -> str: ...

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
