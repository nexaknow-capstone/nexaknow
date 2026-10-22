from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.audit.application.list_audit_events import (
    MAX_EVENTS,
    AuditAccessDenied,
    list_audit_events,
)
from app.audit.application.ports import AuditLog, AuditTrail
from app.audit.domain.events import AuditEvent, AuditOutcome
from app.audit.infrastructure.dependencies import get_audit_log, get_audit_trail
from app.identity.adapters.inbound.authentication import get_authenticated_user_id
from app.identity.application.actor_profile import get_actor_profile
from app.identity.application.get_current_user import UserNotProvisioned
from app.identity.application.ports import UserRepository
from app.identity.infrastructure.dependencies import get_user_repository
from app.shared.infrastructure.request_session import get_session

router = APIRouter(prefix="/audit", tags=["audit"])

NO_STORE = {"Cache-Control": "no-store"}
# action names are dotted lowercase words, such as document.approve
ACTION_PATTERN = r"^[a-z_]+(\.[a-z_]+)*$"


# exactly the stored fields (docs/decisions/0008); names, emails and the
# role at the time are not recorded, so they are not invented here
class AuditEventResponse(BaseModel):
    id: UUID
    occurred_at: datetime
    actor_id: str
    action: str
    outcome: AuditOutcome
    target_id: str | None


class ErrorResponse(BaseModel):
    detail: str


def to_response(event: AuditEvent) -> AuditEventResponse:
    return AuditEventResponse(
        id=event.id,
        occurred_at=event.occurred_at,
        actor_id=event.actor_id,
        action=event.action,
        outcome=event.outcome,
        target_id=event.target_id,
    )


# the caller's role from PostgreSQL, or None when the verified Clerk user
# is not provisioned; the use case refuses both non-Super-Admins and None
def get_actor_role(
    actor_id: Annotated[str, Depends(get_authenticated_user_id)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
) -> str | None:
    try:
        return get_actor_profile(users, actor_id).role
    except UserNotProvisioned:
        return None


# Super Admin only (docs/decisions/0019). Newest first, at most 200 events.
# A refused read commits only its audit event; a successful read changes
# nothing and records nothing
@router.get(
    "/events",
    response_model=list[AuditEventResponse],
    responses={403: {"model": ErrorResponse, "description": "Not a Super Admin"}},
)
def get_audit_events(
    response: Response,
    actor_id: Annotated[str, Depends(get_authenticated_user_id)],
    actor_role: Annotated[str | None, Depends(get_actor_role)],
    trail: Annotated[AuditTrail, Depends(get_audit_trail)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
    action: Annotated[str | None, Query(max_length=64, pattern=ACTION_PATTERN)] = None,
    outcome: AuditOutcome | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_EVENTS)] = MAX_EVENTS,
) -> list[AuditEventResponse]:
    try:
        events = list_audit_events(trail, audit, actor_id, actor_role, action, outcome, limit)
    except AuditAccessDenied:
        session.commit()
        raise HTTPException(
            status_code=403, detail="Audit access not allowed", headers=NO_STORE
        ) from None
    response.headers.update(NO_STORE)
    return [to_response(event) for event in events]
