from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from app.documents.application.list_documents import list_documents
from app.documents.application.ports import DocumentRepository
from app.documents.domain.access_policy import ActorRole, Principal
from app.documents.domain.documents import Document
from app.documents.infrastructure.dependencies import get_document_repository
from app.identity.adapters.inbound.authentication import get_authenticated_user_id
from app.identity.application.actor_profile import ActorProfile, get_actor_profile
from app.identity.application.get_current_user import UserNotProvisioned
from app.identity.application.ports import UserRepository
from app.identity.infrastructure.dependencies import get_user_repository

router = APIRouter(prefix="/documents", tags=["documents"])

NO_STORE = {"Cache-Control": "no-store"}


# listing fields only: storage_key and sha256 are internal storage details,
# and access rules stay out because a rule can name a specific user
class DocumentResponse(BaseModel):
    id: UUID
    filename: str
    content_type: str
    size_bytes: int
    owning_department: str
    uploaded_by: str
    uploaded_at: datetime
    status: str
    reviewed_by: str | None
    reviewed_at: datetime | None


def to_response(document: Document) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        filename=document.file.filename,
        content_type=document.file.content_type,
        size_bytes=document.file.size_bytes,
        owning_department=document.owning_department,
        uploaded_by=document.uploaded_by,
        uploaded_at=document.uploaded_at,
        status=document.status.value,
        reviewed_by=document.reviewed_by,
        reviewed_at=document.reviewed_at,
    )


class UnknownRole(Exception):
    pass


# translates Identity's plain profile into Documents' own Principal
# (docs/decisions/0009); a role Documents does not know is refused
def to_principal(profile: ActorProfile) -> Principal:
    try:
        role = ActorRole(profile.role)
    except ValueError:
        raise UnknownRole(profile.role) from None
    return Principal(profile.user_id, role, profile.department)


# the caller as Documents sees them: identity from the verified Clerk
# session only, role and department from PostgreSQL. Fails closed with 403
def get_principal(
    actor_id: Annotated[str, Depends(get_authenticated_user_id)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
) -> Principal:
    try:
        return to_principal(get_actor_profile(users, actor_id))
    except (UserNotProvisioned, UnknownRole):
        raise HTTPException(status_code=403, detail="Access denied", headers=NO_STORE)


# read-only: the visibility rule is applied in the query and again in the
# use case; no-store keeps listings out of browser and proxy caches
@router.get("", response_model=list[DocumentResponse])
def get_documents(
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
) -> list[DocumentResponse]:
    response.headers.update(NO_STORE)
    return [to_response(document) for document in list_documents(documents, principal)]
