from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
)
from app.documents.application.ports import DocumentRepository
from app.shared.infrastructure.request_session import get_session


# wiring: the DocumentRepository port is implemented by the SQLAlchemy
# adapter, built on the current request's session
def get_document_repository(
    session: Annotated[Session, Depends(get_session)],
) -> DocumentRepository:
    return SqlAlchemyDocumentRepository(session)
