from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.documents.adapters.outbound.directory.identity_user_directory import (
    IdentityUserDirectory,
)
from app.documents.adapters.outbound.ledger.local_ledger import LocalPurgeLedger, NoPurgeLedger
from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDeletionRequestRepository,
    SqlAlchemyDocumentRepository,
)
from app.documents.adapters.outbound.scanning.clamav_scanner import ClamAvScanner
from app.documents.adapters.outbound.storage.local_storage import LocalDocumentStorage
from app.documents.application.ports import (
    DeletionRequestRepository,
    DocumentRepository,
    DocumentStorage,
    MalwareScanner,
    PurgeLedger,
    UserDirectory,
)
from app.documents.infrastructure.config import (
    get_clamav_settings,
    get_document_storage_dir,
    get_max_upload_bytes,
    get_purge_ledger_dir,
)
from app.identity.application.ports import UserRepository
from app.identity.infrastructure.dependencies import get_user_repository
from app.shared.infrastructure.request_session import get_session


# wiring: the DocumentRepository port is implemented by the SQLAlchemy
# adapter, built on the current request's session
def get_document_repository(
    session: Annotated[Session, Depends(get_session)],
) -> DocumentRepository:
    return SqlAlchemyDocumentRepository(session)


# Identity answers on the same request session as the rest of the upload
def get_user_directory(
    users: Annotated[UserRepository, Depends(get_user_repository)],
) -> UserDirectory:
    return IdentityUserDirectory(users)


@dataclass(frozen=True)
class UploadServices:
    storage: DocumentStorage
    scanner: MalwareScanner
    max_bytes: int


# storage, scanner and size limit from the environment. Raises
# DocumentConfigurationError when something is missing, so uploads are
# refused rather than stored somewhere unexpected or accepted unscanned
def build_upload_services() -> UploadServices:
    clamav = get_clamav_settings()
    return UploadServices(
        storage=LocalDocumentStorage(get_document_storage_dir()),
        scanner=ClamAvScanner(clamav.host, clamav.port, clamav.timeout_seconds),
        max_bytes=get_max_upload_bytes(),
    )


def get_deletion_request_repository(
    session: Annotated[Session, Depends(get_session)],
) -> DeletionRequestRepository:
    return SqlAlchemyDeletionRequestRepository(session)


# the stored originals, for downloads and purges; raises
# DocumentConfigurationError when DOCUMENT_STORAGE_DIR is missing
def build_document_storage() -> DocumentStorage:
    return LocalDocumentStorage(get_document_storage_dir())


# no ledger folder: every purge fails closed (ledger_unavailable)
def build_purge_ledger() -> PurgeLedger:
    folder = get_purge_ledger_dir()
    return LocalPurgeLedger(folder) if folder else NoPurgeLedger()
