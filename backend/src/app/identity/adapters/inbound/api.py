from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy.orm import Session

from app.audit.application.ports import AuditLog
from app.audit.infrastructure.dependencies import get_audit_log
from app.identity.adapters.inbound.authentication import get_active_user_id
from app.identity.application.account_status import OwnStatusChange, set_account_status
from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.change_user_access import (
    AccessChangeRefused,
    change_user_access,
)
from app.identity.application.get_current_user import (
    UserNotProvisioned,
    get_current_user,
)
from app.identity.application.load_user_for_management import (
    UserNotFound,
    load_user_for_management,
)
from app.identity.application.list_users import ListedUser, list_users
from app.identity.application.ports import ContactDirectory, UserRepository
from app.identity.application.provision_user import (
    UserAlreadyProvisioned,
    provision_user,
)
from app.identity.application.set_job_title import set_job_title
from app.identity.domain.users import (
    CLERK_USER_ID_PATTERN,
    MAX_USER_ID_LENGTH,
    InvalidDepartment,
    InvalidJobTitle,
    Role,
    User,
)
from app.identity.infrastructure.dependencies import (
    get_contact_directory,
    get_user_repository,
)
from app.shared.infrastructure.request_session import get_session

router = APIRouter(prefix="/identity", tags=["identity"])

NO_STORE = {"Cache-Control": "no-store"}


class ManagedUserResponse(BaseModel):
    id: str
    role: str
    department: str
    job_title: str | None
    # false while the account is disabled (docs/decisions/0023)
    active: bool


# the target and the actor are not in the body: the target is in the path
# and the actor comes from the verified Clerk session. null clears the title;
# the use case validates it after the actor is authorized
class JobTitleRequest(BaseModel):
    job_title: str | None


# the actor is not part of the body: it always comes from the verified
# Clerk session
class ProvisionUserRequest(BaseModel):
    # the domain's Clerk id rule (identity/domain/users.py), never trimmed
    user_id: str = Field(max_length=MAX_USER_ID_LENGTH, pattern=CLERK_USER_ID_PATTERN)
    role: Role
    department: str = Field(min_length=1, max_length=255)


# job_title is descriptive profile data (docs/decisions/0015); it never
# feeds authorization, which uses role and department only
class CurrentUserResponse(BaseModel):
    id: str
    role: str
    department: str
    job_title: str | None


def to_response(user: User) -> ManagedUserResponse:
    return ManagedUserResponse(
        id=user.id,
        role=user.role.value,
        department=user.department,
        job_title=user.job_title,
        active=not user.is_disabled,
    )


# the caller's own profile: the id comes only from the verified Clerk
# session (there is no user parameter), and role, department and job title
# come from PostgreSQL. no-store keeps personal data out of browser and
# proxy caches
@router.get("/me", response_model=CurrentUserResponse)
def get_me(
    response: Response,
    actor_id: Annotated[str, Depends(get_active_user_id)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
) -> CurrentUserResponse:
    response.headers["Cache-Control"] = "no-store"
    try:
        user = get_current_user(users, actor_id)
    except UserNotProvisioned:
        raise HTTPException(
            status_code=403,
            detail="User not provisioned",
            headers={"Cache-Control": "no-store"},
        )
    return CurrentUserResponse(
        id=user.id, role=user.role.value, department=user.department, job_title=user.job_title
    )


# HTTP only: the actor comes from the verified Clerk session, never from
# the request; the use case loads the users and enforces authorization
@router.get("/users/{target_id}", response_model=ManagedUserResponse)
def get_user_for_management(
    target_id: str,
    actor_id: Annotated[str, Depends(get_active_user_id)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
) -> ManagedUserResponse:
    try:
        user = load_user_for_management(users, actor_id, target_id)
    except UserNotFound:
        raise HTTPException(status_code=404, detail="User not found")
    except UserManagementDenied:
        raise HTTPException(status_code=403, detail="User management not allowed")
    return to_response(user)


# this request is one transaction: users, audit and session below are the
# same session, and commit() here is the only place it ends successfully.
# Any other exception closes the session without committing (rollback)
@router.post("/users", response_model=ManagedUserResponse, status_code=201)
def provision(
    body: ProvisionUserRequest,
    response: Response,
    actor_id: Annotated[str, Depends(get_active_user_id)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> ManagedUserResponse:
    try:
        result = provision_user(
            users, audit, actor_id, body.user_id, body.role, body.department
        )
    except UserManagementDenied:
        # keep the audit record of the denied attempt; no user was changed
        session.commit()
        raise HTTPException(status_code=403, detail="User management not allowed")
    except InvalidDepartment as error:
        # fixed messages from the domain, never input; nothing was stored
        raise HTTPException(status_code=422, detail=str(error), headers=NO_STORE) from None
    except UserAlreadyProvisioned:
        raise HTTPException(
            status_code=409, detail="User already provisioned with different details"
        )

    session.commit()
    if not result.created:
        response.status_code = status.HTTP_200_OK
    return to_response(result.user)


# Super Admin only (docs/decisions/0015). One transaction: the title and its
# audit event commit together; a denial commits only its audit event.
# Unauthorized callers get 403 before the target is looked up, so they
# cannot learn whether a user exists
@router.put("/users/{target_id}/job-title", response_model=ManagedUserResponse)
def put_job_title(
    target_id: str,
    body: JobTitleRequest,
    response: Response,
    actor_id: Annotated[str, Depends(get_active_user_id)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> ManagedUserResponse:
    try:
        user = set_job_title(users, audit, actor_id, target_id, body.job_title)
    except UserManagementDenied:
        session.commit()
        raise HTTPException(
            status_code=403, detail="User management not allowed", headers=NO_STORE
        ) from None
    except UserNotFound:
        raise HTTPException(status_code=404, detail="User not found", headers=NO_STORE) from None
    except InvalidJobTitle as error:
        # the messages are fixed strings from the domain, never input
        raise HTTPException(status_code=422, detail=str(error), headers=NO_STORE) from None

    session.commit()
    response.headers.update(NO_STORE)
    return to_response(user)


# a row of the Super Admin's Users screen (docs/decisions/0021): access data
# from PostgreSQL, name and email from Clerk for display only (null when
# Clerk does not know them or is unavailable)
class ListedUserResponse(ManagedUserResponse):
    name: str | None
    email: str | None


def to_listed_response(listed: ListedUser) -> ListedUserResponse:
    user = listed.user
    return ListedUserResponse(
        id=user.id,
        role=user.role.value,
        department=user.department,
        job_title=user.job_title,
        active=not user.is_disabled,
        name=listed.contact.name,
        email=listed.contact.email,
    )


# Super Admin only. A refusal commits only its audit event; a successful
# read records nothing
@router.get("/users", response_model=list[ListedUserResponse])
def get_users(
    response: Response,
    actor_id: Annotated[str, Depends(get_active_user_id)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
    directory: Annotated[ContactDirectory, Depends(get_contact_directory)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> list[ListedUserResponse]:
    try:
        listed = list_users(users, audit, directory, actor_id)
    except UserManagementDenied:
        session.commit()
        raise HTTPException(
            status_code=403, detail="User management not allowed", headers=NO_STORE
        ) from None
    response.headers.update(NO_STORE)
    return [to_listed_response(row) for row in listed]


# role and department together, so a promotion and its department are one
# audited change
class AccessRequest(BaseModel):
    role: Role
    department: str = Field(max_length=255)


# Super Admin only (docs/decisions/0021). One transaction: the change and
# its audit event commit together; a denial commits only its audit event.
# 409 for changing your own access or demoting the last Super Admin
@router.put("/users/{target_id}/access", response_model=ManagedUserResponse)
def put_access(
    target_id: str,
    body: AccessRequest,
    response: Response,
    actor_id: Annotated[str, Depends(get_active_user_id)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> ManagedUserResponse:
    try:
        user = change_user_access(users, audit, actor_id, target_id, body.role, body.department)
    except UserManagementDenied:
        session.commit()
        raise HTTPException(
            status_code=403, detail="User management not allowed", headers=NO_STORE
        ) from None
    except UserNotFound:
        raise HTTPException(status_code=404, detail="User not found", headers=NO_STORE) from None
    except InvalidDepartment as error:
        # fixed messages from the domain, never input
        raise HTTPException(status_code=422, detail=str(error), headers=NO_STORE) from None
    except AccessChangeRefused as refusal:
        raise HTTPException(status_code=409, detail=str(refusal), headers=NO_STORE) from None

    session.commit()
    response.headers.update(NO_STORE)
    return to_response(user)


class StatusRequest(BaseModel):
    # strict: "no" or 0 must not quietly disable an account
    active: StrictBool


# Super Admin only (docs/decisions/0023): offboarding disables an account,
# and the same endpoint re-enables it. One transaction: the change and its
# audit event commit together; a denial commits only its audit event. 409
# for changing your own account
@router.put("/users/{target_id}/status", response_model=ManagedUserResponse)
def put_status(
    target_id: str,
    body: StatusRequest,
    response: Response,
    actor_id: Annotated[str, Depends(get_active_user_id)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> ManagedUserResponse:
    try:
        user = set_account_status(users, audit, actor_id, target_id, body.active)
    except UserManagementDenied:
        session.commit()
        raise HTTPException(
            status_code=403, detail="User management not allowed", headers=NO_STORE
        ) from None
    except UserNotFound:
        raise HTTPException(status_code=404, detail="User not found", headers=NO_STORE) from None
    except OwnStatusChange as refusal:
        raise HTTPException(status_code=409, detail=str(refusal), headers=NO_STORE) from None

    session.commit()
    response.headers.update(NO_STORE)
    return to_response(user)
