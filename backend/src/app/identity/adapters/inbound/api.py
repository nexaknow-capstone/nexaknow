from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.audit.application.ports import AuditLog
from app.audit.infrastructure.dependencies import get_audit_log
from app.identity.adapters.inbound.authentication import get_authenticated_user_id
from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.get_current_user import (
    UserNotProvisioned,
    get_current_user,
)
from app.identity.application.load_user_for_management import (
    UserNotFound,
    load_user_for_management,
)
from app.identity.application.ports import UserRepository
from app.identity.application.provision_user import (
    UserAlreadyProvisioned,
    provision_user,
)
from app.identity.domain.users import Role, User
from app.identity.infrastructure.dependencies import get_user_repository
from app.shared.infrastructure.request_session import get_session

router = APIRouter(prefix="/identity", tags=["identity"])


class ManagedUserResponse(BaseModel):
    id: str
    role: str
    department: str


# the actor is not part of the body: it always comes from the verified
# Clerk session
class ProvisionUserRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=255)
    role: Role
    department: str = Field(min_length=1, max_length=255)


class CurrentUserResponse(BaseModel):
    id: str
    role: str
    department: str


def to_response(user: User) -> ManagedUserResponse:
    return ManagedUserResponse(id=user.id, role=user.role.value, department=user.department)


# the caller's own profile: the id comes only from the verified Clerk
# session (there is no user parameter), and role and department come from
# PostgreSQL. no-store keeps personal data out of browser and proxy caches
@router.get("/me", response_model=CurrentUserResponse)
def get_me(
    response: Response,
    actor_id: Annotated[str, Depends(get_authenticated_user_id)],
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
        id=user.id, role=user.role.value, department=user.department
    )


# HTTP only: the actor comes from the verified Clerk session, never from
# the request; the use case loads the users and enforces authorization
@router.get("/users/{target_id}", response_model=ManagedUserResponse)
def get_user_for_management(
    target_id: str,
    actor_id: Annotated[str, Depends(get_authenticated_user_id)],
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
    actor_id: Annotated[str, Depends(get_authenticated_user_id)],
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
    except UserAlreadyProvisioned:
        raise HTTPException(
            status_code=409, detail="User already provisioned with different details"
        )

    session.commit()
    if not result.created:
        response.status_code = status.HTTP_200_OK
    return to_response(result.user)
