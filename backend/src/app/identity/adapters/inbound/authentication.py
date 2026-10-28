from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from clerk_backend_api import authenticate_request
from sqlalchemy.orm import Session

from app.audit.application.ports import AuditLog
from app.audit.infrastructure.dependencies import get_audit_log
from app.identity.application.account_status import AccountDisabled, ensure_active_account
from app.identity.application.ports import UserRepository
from app.identity.infrastructure.clerk_config import get_clerk_options
from app.identity.infrastructure.dependencies import get_user_repository
from app.shared.infrastructure.request_session import get_session

# documents the Bearer scheme in OpenAPI so Swagger can send the token;
# auto_error=False means it never rejects requests itself
bearer_scheme = HTTPBearer(auto_error=False)


# FastAPI dependency: verifies the Clerk session token on the request and
# returns the authenticated Clerk user id, which is our users.id
# (docs/decisions/0006). Authentication only; authorization stays in the
# application and domain layers. Clerk's authenticate_request is the only
# verifier; the bearer credentials are intentionally not used here.
# Endpoints depend on get_active_user_id below, never on this directly
def get_authenticated_user_id(
    request: Request,
    _credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
    ],
) -> str:
    state = authenticate_request(request, get_clerk_options())
    if not state.is_signed_in:
        # generic message: token contents and failure details are not exposed
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return state.payload["sub"]


# the caller's id for every endpoint: a verified Clerk session whose account
# is not disabled (docs/decisions/0023). A disabled account gets 403 even
# though Clerk still accepts its session; only the audit record of the
# attempt is committed
def get_active_user_id(
    actor_id: Annotated[str, Depends(get_authenticated_user_id)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
) -> str:
    try:
        ensure_active_account(users, audit, actor_id)
    except AccountDisabled:
        session.commit()
        raise HTTPException(
            status_code=403, detail="Account disabled", headers={"Cache-Control": "no-store"}
        ) from None
    return actor_id
