from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from clerk_backend_api import authenticate_request

from app.identity.infrastructure.clerk_config import get_clerk_options

# documents the Bearer scheme in OpenAPI so Swagger can send the token;
# auto_error=False means it never rejects requests itself
bearer_scheme = HTTPBearer(auto_error=False)


# FastAPI dependency: verifies the Clerk session token on the request and
# returns the authenticated Clerk user id, which is our users.id
# (docs/decisions/0006). Authentication only; authorization stays in the
# application and domain layers. Clerk's authenticate_request is the only
# verifier; the bearer credentials are intentionally not used here.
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
