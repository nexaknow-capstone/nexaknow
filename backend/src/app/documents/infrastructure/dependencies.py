from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.documents.adapters.outbound.directory.identity_user_directory import (
    IdentityUserDirectory,
)
from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
)
from app.documents.adapters.outbound.scanning.clamav_scanner import ClamAvScanner
from app.documents.adapters.outbound.storage.local_storage import LocalDocumentStorage
from app.documents.application.ports import (
    DocumentRepository,
    DocumentStorage,
    MalwareScanner,
    UserDirectory,
)
from app.documents.infrastructure.config import (
    get_clamav_settings,
    get_document_storage_dir,
    get_max_upload_bytes,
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
