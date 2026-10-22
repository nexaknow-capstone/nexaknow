from uuid import UUID, uuid4

import pytest

from app.documents.application.ports import ScanVerdict
from app.documents.domain.access_policy import Principal
from app.documents.domain.documents import Document, is_listed_for

# in-memory stand-ins for the Documents ports


class FakeDocumentRepository:
    def __init__(self, *documents: Document):
        self.documents = {document.id: document for document in documents}

    def save(self, document: Document) -> None:
        self.documents[document.id] = document

    def get(self, document_id: UUID) -> Document | None:
        return self.documents.get(document_id)

    def get_for_update(self, document_id: UUID) -> Document | None:
        return self.get(document_id)

    # follows the port contract: the same visibility as the domain rule
    def list_for(self, principal: Principal) -> list[Document]:
        return [d for d in self.documents.values() if is_listed_for(d, principal)]


class FakeStorage:
    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.deleted: list[str] = []

    def put(self, content: bytes) -> str:
        key = uuid4().hex
        self.files[key] = content
        return key

    def delete(self, storage_key: str) -> None:
        self.files.pop(storage_key, None)
        self.deleted.append(storage_key)


class FakeScanner:
    def __init__(self, verdict: ScanVerdict = ScanVerdict.CLEAN):
        self.verdict = verdict
        self.scanned = 0

    def scan(self, content: bytes) -> ScanVerdict:
        self.scanned += 1
        return self.verdict


class FakeDirectory:
    def __init__(self, departments: dict[str, str] | None = None):
        self.departments = departments or {}

    def department_of(self, user_id: str) -> str | None:
        return self.departments.get(user_id)


@pytest.fixture
def document_repository():
    return FakeDocumentRepository()


@pytest.fixture
def storage():
    return FakeStorage()


@pytest.fixture
def scanner_returning():
    return FakeScanner


@pytest.fixture
def directory():
    return FakeDirectory({"user_ana": "finance", "user_hr": "hr"})
