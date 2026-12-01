from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, TypeAdapter
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from app.audit.application.ports import AuditLog
from app.audit.infrastructure.dependencies import get_audit_log
from app.documents.application.file_validation import (
    FileTooLarge,
    InvalidUpload,
    normalize_filename,
)
from app.documents.application.list_documents import list_documents
from app.documents.application.ports import (
    DeletionRequestRepository,
    DocumentRepository,
    ScanVerdict,
    UserDirectory,
)
from app.documents.application.review_document import (
    DocumentNotFound,
    approve_document,
    reject_document,
)
from app.documents.application.upload_document import (
    RulesOutOfScope,
    UploadBlocked,
    UploadRequest,
    authorize_access_rules,
    authorize_uploader,
    upload_document,
)
from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
    normalize_department,
)
from app.documents.domain.documents import (
    Document,
    InvalidDocumentTransition,
    ReviewNotAllowed,
    UploadNotAllowed,
)
from app.documents.infrastructure.config import DocumentConfigurationError
from app.documents.infrastructure.dependencies import (
    UploadServices,
    build_upload_services,
    get_deletion_request_repository,
    get_document_repository,
    get_user_directory,
)
from app.identity.adapters.inbound.authentication import get_active_user_id
from app.identity.application.actor_profile import ActorProfile, get_actor_profile
from app.identity.application.get_current_user import UserNotProvisioned
from app.identity.application.ports import UserRepository
from app.identity.infrastructure.dependencies import get_user_repository
from app.shared.infrastructure.request_session import get_session

router = APIRouter(prefix="/documents", tags=["documents"])

NO_STORE = {"Cache-Control": "no-store"}
MAX_ACCESS_RULES = 50
MAX_TEXT_LENGTH = 255


# a pending Manager deletion request on a listed document, shown only to
# Super Admins and to the Manager who asked (docs/decisions/0020). The
# reason is not part of the listing
class PendingRequestResponse(BaseModel):
    id: UUID
    requested_at: datetime
    mine: bool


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
    deletion_request: PendingRequestResponse | None = None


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


# one access rule as sent in the upload form (docs/decisions/0013)
class AccessRuleInput(BaseModel):
    effect: RuleEffect
    subject_type: SubjectType
    # as sent: how it is cleaned depends on the subject type (to_access_rule)
    subject_value: str = Field(max_length=MAX_TEXT_LENGTH)


ACCESS_RULES = TypeAdapter(list[AccessRuleInput])


# a department value is validated by the one department rule, exactly as
# Identity validates users' departments (docs/decisions/0034), so both APIs
# accept the same inputs; role and user values are trimmed as before.
# Raises ValueError, which callers answer with 422
def to_access_rule(rule: AccessRuleInput) -> AccessRule:
    if rule.subject_type is SubjectType.DEPARTMENT:
        value = normalize_department(rule.subject_value)
    else:
        value = rule.subject_value.strip()
    return AccessRule(rule.effect, rule.subject_type, value)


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


def forbidden(detail: str) -> HTTPException:
    return HTTPException(status_code=403, detail=detail, headers=NO_STORE)


# the caller as Documents sees them: identity from the verified Clerk
# session only, role and department from PostgreSQL. Fails closed with 403
def get_principal(
    actor_id: Annotated[str, Depends(get_active_user_id)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
) -> Principal:
    try:
        return to_principal(get_actor_profile(users, actor_id))
    except (UserNotProvisioned, UnknownRole):
        raise forbidden("Access denied")


# how the endpoint gets its storage, scanner and size limit. A builder
# rather than the services themselves, so the configuration is read only
# after the caller is authorized; tests replace it with their own
def get_upload_services_builder() -> Callable[[], UploadServices]:
    return build_upload_services


# missing scanner or storage configuration refuses uploads (fail closed)
def load_upload_services(build: Callable[[], UploadServices]) -> UploadServices:
    try:
        return build()
    except DocumentConfigurationError:
        raise HTTPException(
            status_code=503, detail="Uploads are not available", headers=NO_STORE
        ) from None


def invalid(detail: str) -> HTTPException:
    return HTTPException(status_code=422, detail=detail, headers=NO_STORE)


# access_rules arrives as a JSON array in a form field; an empty array is
# valid and, with deny by default, makes the document visible to no one
# but Super Admins (and a Manager's own pending upload) until rules exist
def parse_access_rules(raw: str | None) -> tuple[AccessRule, ...]:
    if raw is None:
        raise invalid("Invalid access rules")
    try:
        rules = ACCESS_RULES.validate_json(raw)
        if len(rules) > MAX_ACCESS_RULES:
            raise ValueError("too many rules")
        # AccessRule itself rejects unknown roles in role rules
        return tuple(to_access_rule(rule) for rule in rules)
    # pydantic's ValidationError is a ValueError, so this covers bad JSON too
    except ValueError:
        raise invalid("Invalid access rules") from None


# the upload form as sent, with nothing validated yet. Missing fields are
# None or empty, so they can be checked after authorization instead of
# being rejected by FastAPI before it (docs/decisions/0013)
@dataclass(frozen=True)
class UploadForm:
    file: UploadFile | None
    owning_department: str
    access_rules: str | None


# reads the multipart body only after Clerk authentication and the
# provisioning check, since FastAPI resolves dependencies in order. The
# form's temporary files are closed when the request ends
async def read_upload_form(request: Request) -> AsyncIterator[UploadForm]:
    async with request.form(max_files=1, max_fields=20) as form:
        file = form.get("file")
        department = form.get("owning_department")
        rules = form.get("access_rules")
        yield UploadForm(
            file=file if isinstance(file, UploadFile) else None,
            owning_department=department if isinstance(department, str) else "",
            access_rules=rules if isinstance(rules, str) else None,
        )


class ErrorResponse(BaseModel):
    detail: str


# the form is read by read_upload_form, not declared as FastAPI form
# parameters, so the request body is documented here; same schema as
# FastAPI would generate, with all three fields required
UPLOAD_OPENAPI = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["file", "owning_department", "access_rules"],
                    "properties": {
                        "file": {
                            "type": "string",
                            "contentMediaType": "application/octet-stream",
                            "description": "PDF, TXT, CSV, DOCX, XLSX or PPTX, at most 25 MiB",
                        },
                        "owning_department": {"type": "string", "maxLength": MAX_TEXT_LENGTH},
                        "access_rules": {
                            "type": "string",
                            "description": (
                                "JSON array of {effect: allow|deny, subject_type: "
                                "role|department|user, subject_value}; [] is allowed"
                            ),
                        },
                    },
                }
            }
        },
    }
}
UPLOAD_RESPONSES: dict[int | str, dict] = {
    status: {"model": ErrorResponse, "description": description}
    for status, description in {
        403: "Not provisioned, or not allowed to upload these rules or into this department",
        413: "File exceeds the maximum upload size",
        422: "Invalid file, filename, owning department or access rules, or an infected file",
        503: "The file could not be scanned, or uploads are not configured",
    }.items()
}


# read-only: the visibility rule is applied in the query and again in the
# use case; no-store keeps listings out of browser and proxy caches
@router.get("", response_model=list[DocumentResponse])
def get_documents(
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    requests: Annotated[DeletionRequestRepository, Depends(get_deletion_request_repository)],
) -> list[DocumentResponse]:
    response.headers.update(NO_STORE)
    listed = [to_response(document) for document in list_documents(documents, principal)]
    if principal.role is ActorRole.EMPLOYEE:
        return listed
    pending = {r.document_id: r for r in requests.list_pending()}
    for row in listed:
        request = pending.get(row.id)
        mine = request is not None and request.requested_by == principal.user_id
        if request and (principal.role is ActorRole.SUPER_ADMIN or mine):
            row.deletion_request = PendingRequestResponse(
                id=request.id, requested_at=request.requested_at, mine=mine
            )
    return listed


# upload (docs/decisions/0013). The uploader comes only from the verified
# session. Authorization runs first, before anything in the form is parsed,
# the services are configured or the file is read, so an unauthorized
# caller always gets 403 and an audited denial. One transaction: the
# document, its rules and its audit events commit together, and denied or
# blocked attempts commit only their audit event
@router.post(
    "",
    response_model=DocumentResponse,
    status_code=201,
    responses=UPLOAD_RESPONSES,
    openapi_extra=UPLOAD_OPENAPI,
)
def post_document(
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    form: Annotated[UploadForm, Depends(read_upload_form)],
    build_services: Annotated[
        Callable[[], UploadServices], Depends(get_upload_services_builder)
    ],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    directory: Annotated[UserDirectory, Depends(get_user_directory)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> DocumentResponse:
    # as sent; the Manager check compares its canonical form
    department = form.owning_department
    try:
        authorize_uploader(audit, principal, department)
        rules = parse_access_rules(form.access_rules)
        authorize_access_rules(audit, directory, principal, rules)
    except (UploadNotAllowed, RulesOutOfScope):
        # one message for every case, so it never reveals which users
        # belong to a department
        session.commit()
        raise forbidden("Upload not allowed") from None

    # only a Super Admin can reach this with a blank or overlong department;
    # anyone else was refused above
    try:
        # the one department rule (docs/decisions/0034), as for users: stored
        # canonical, and anything else refused here, before the file is read
        department = normalize_department(department)
    except ValueError:
        raise invalid("Invalid owning department") from None
    if form.file is None:
        raise invalid("File is required")
    services = load_upload_services(build_services)

    try:
        request = UploadRequest(
            filename=normalize_filename(form.file.filename),
            # bounded read: one byte over the limit is enough to reject it
            content=form.file.file.read(services.max_bytes + 1),
            owning_department=department,
            access_rules=rules,
        )
        document = upload_document(
            documents,
            services.storage,
            services.scanner,
            directory,
            audit,
            principal,
            request,
            services.max_bytes,
        )
    except FileTooLarge:
        raise HTTPException(
            status_code=413, detail="File exceeds the maximum upload size", headers=NO_STORE
        ) from None
    except InvalidUpload as error:
        # the messages are fixed strings from file_validation, never input
        raise invalid(str(error)) from None
    except UploadBlocked as blocked:
        session.commit()
        if blocked.verdict is ScanVerdict.INFECTED:
            raise invalid("File was blocked by malware scanning") from None
        raise HTTPException(
            status_code=503, detail="File could not be scanned. Try again later.", headers=NO_STORE
        ) from None

    try:
        session.commit()
    except Exception as commit_error:
        # the file is already stored: without its database row it would be
        # orphaned, so it is deleted even if the rollback fails too. The
        # commit error is the one raised (a 500 with no details for the
        # client); a rollback failure is attached to it, not hidden
        try:
            session.rollback()
        except Exception as rollback_error:  # noqa: BLE001 - kept as a note on the original error
            commit_error.add_note(f"rollback also failed: {rollback_error!r}")
        finally:
            services.storage.delete(document.file.storage_key)
        raise

    response.headers.update(NO_STORE)
    return to_response(document)


# optional replacement rules on approval (specification decision 34,
# docs/decisions/0017): omitted or null keeps the uploader's proposed rules;
# [] replaces them with none, which with deny by default hides the document
# from everyone but Super Admins
class ApproveRequest(BaseModel):
    access_rules: list[AccessRuleInput] | None = Field(
        default=None, max_length=MAX_ACCESS_RULES
    )


REVIEW_RESPONSES: dict[int | str, dict] = {
    status: {"model": ErrorResponse, "description": description}
    for status, description in {
        403: "Not provisioned, or not a Super Admin",
        404: "No document with this id",
        409: "The document is no longer pending approval",
    }.items()
}


# shared by approve and reject: one transaction, so the new status and its
# audit event commit together; a denial commits only its audit event.
# Authorization runs before the lookup, so a refused caller cannot learn
# whether a document id exists
def _review(session: Session, decide: Callable[[], Document]) -> DocumentResponse:
    try:
        document = decide()
    except ReviewNotAllowed:
        session.commit()
        raise forbidden("Review not allowed") from None
    except DocumentNotFound:
        raise HTTPException(
            status_code=404, detail="Document not found", headers=NO_STORE
        ) from None
    except InvalidDocumentTransition:
        # already approved or rejected, for example by another Super Admin
        raise HTTPException(
            status_code=409, detail="Document is not pending approval", headers=NO_STORE
        ) from None
    session.commit()
    return to_response(document)


@router.post(
    "/{document_id}/approve", response_model=DocumentResponse, responses=REVIEW_RESPONSES
)
def post_approve(
    document_id: UUID,
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
    body: ApproveRequest | None = None,
) -> DocumentResponse:
    rules = None
    if body is not None and body.access_rules is not None:
        try:
            # AccessRule itself rejects unknown roles in role rules
            rules = tuple(to_access_rule(rule) for rule in body.access_rules)
        except ValueError:
            raise invalid("Invalid access rules") from None
    result = _review(
        session, lambda: approve_document(documents, audit, principal, document_id, rules)
    )
    response.headers.update(NO_STORE)
    return result


@router.post(
    "/{document_id}/reject", response_model=DocumentResponse, responses=REVIEW_RESPONSES
)
def post_reject(
    document_id: UUID,
    response: Response,
    principal: Annotated[Principal, Depends(get_principal)],
    documents: Annotated[DocumentRepository, Depends(get_document_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> DocumentResponse:
    result = _review(session, lambda: reject_document(documents, audit, principal, document_id))
    response.headers.update(NO_STORE)
    return result
