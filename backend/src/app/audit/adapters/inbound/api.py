from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.audit.application.list_audit_events import (
    MAX_EVENTS,
    AuditAccessDenied,
    InvalidAuditFilter,
    list_audit_events,
)
from app.audit.application.ports import AuditFilter, AuditLog, AuditTrail
from app.audit.domain.events import AuditEvent, AuditOutcome
from app.audit.infrastructure.dependencies import get_audit_log, get_audit_trail
from app.identity.adapters.inbound.authentication import get_active_user_id
from app.identity.application.actor_profile import get_actor_profile
from app.identity.application.get_current_user import UserNotProvisioned
from app.identity.application.ports import UserRepository
from app.identity.infrastructure.dependencies import get_user_repository
from app.shared.infrastructure.request_session import get_session

router = APIRouter(prefix="/audit", tags=["audit"])

NO_STORE = {"Cache-Control": "no-store"}
# action names are dotted lowercase words, such as document.approve
ACTION_PATTERN = r"^[a-z_]+(\.[a-z_]+)*$"
# an actor id as recorded (a Clerk user id or a system actor such as
# system:retention) and a department id as recorded (docs/decisions/0034):
# printable, no surrounding spaces; both are matched exactly
ACTOR_PATTERN = r"^[A-Za-z0-9_:.\-]+$"
DEPARTMENT_PATTERN = r"^[^\s\x00-\x1f\x7f](?:[^\x00-\x1f\x7f]*[^\s\x00-\x1f\x7f])?$"
MAX_TEXT_LENGTH = 255


# exactly the stored fields (docs/decisions/0008, 0035); names, emails and
# the role at the time are not recorded, so they are not invented here.
# department is the actor's department when the event was recorded, null
# when it was not recorded (every event from before 0035)
class AuditEventResponse(BaseModel):
    id: UUID
    occurred_at: datetime
    actor_id: str
    action: str
    outcome: AuditOutcome
    target_id: str | None
    department: str | None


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
        department=event.department,
    )


# the caller's role from PostgreSQL, or None when the verified Clerk user
# is not provisioned; the use case refuses both non-Super-Admins and None
def get_actor_role(
    actor_id: Annotated[str, Depends(get_active_user_id)],
    users: Annotated[UserRepository, Depends(get_user_repository)],
) -> str | None:
    try:
        return get_actor_profile(users, actor_id).role
    except UserNotProvisioned:
        return None


# Super Admin only (docs/decisions/0019). Newest first, at most 200 events.
# Filters (docs/decisions/0035), all applied in the database query: action,
# outcome, actor, department (only events that recorded one), and a period
# from (included) to (excluded), each with a timezone. A refused read
# commits only its audit event; a successful read changes nothing and
# records nothing
@router.get(
    "/events",
    response_model=list[AuditEventResponse],
    responses={
        403: {"model": ErrorResponse, "description": "Not a Super Admin"},
        422: {"description": "Invalid filter, a time without a timezone, or from not before to"},
    },
)
def get_audit_events(
    response: Response,
    actor_id: Annotated[str, Depends(get_active_user_id)],
    actor_role: Annotated[str | None, Depends(get_actor_role)],
    trail: Annotated[AuditTrail, Depends(get_audit_trail)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    session: Annotated[Session, Depends(get_session)],
    action: Annotated[str | None, Query(max_length=64, pattern=ACTION_PATTERN)] = None,
    outcome: AuditOutcome | None = None,
    actor: Annotated[str | None, Query(max_length=MAX_TEXT_LENGTH, pattern=ACTOR_PATTERN)] = None,
    department: Annotated[
        str | None, Query(max_length=MAX_TEXT_LENGTH, pattern=DEPARTMENT_PATTERN)
    ] = None,
    occurred_from: Annotated[datetime | None, Query(alias="from")] = None,
    occurred_to: Annotated[datetime | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_EVENTS)] = MAX_EVENTS,
) -> list[AuditEventResponse]:
    audit_filter = AuditFilter(
        action=action,
        outcome=outcome,
        actor_id=actor,
        department=department,
        occurred_from=occurred_from,
        occurred_to=occurred_to,
    )
    try:
        events = list_audit_events(trail, audit, actor_id, actor_role, audit_filter, limit)
    except AuditAccessDenied:
        session.commit()
        raise HTTPException(
            status_code=403, detail="Audit access not allowed", headers=NO_STORE
        ) from None
    except InvalidAuditFilter as error:
        # fixed messages from the use case, never input
        raise HTTPException(status_code=422, detail=str(error), headers=NO_STORE) from None
    response.headers.update(NO_STORE)
    return [to_response(event) for event in events]
