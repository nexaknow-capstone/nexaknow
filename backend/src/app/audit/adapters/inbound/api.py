from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.report.writers import to_csv, to_xlsx
from app.audit.application.export_audit_events import (
    MAX_EXPORT_EVENTS,
    ExportRateLimited,
    ExportTooLarge,
    export_audit_events,
)
from app.audit.application.list_audit_events import (
    MAX_EVENTS,
    AuditAccessDenied,
    InvalidAuditFilter,
    list_audit_events,
)
from app.audit.application.ports import (
    AuditFilter,
    AuditLog,
    AuditTrail,
    ExportLimiter,
    ReportNames,
)
from app.audit.domain.events import AuditEvent, AuditOutcome
from app.audit.infrastructure.dependencies import (
    get_audit_log,
    get_audit_trail,
    get_export_limiter,
    get_report_names,
)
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


# the same filters as GET /audit/events, in a JSON body: a report is an
# action (it is audited and counted against a limit), and filters such as a
# person's id stay out of URLs and their logs (docs/decisions/0036)
class ExportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["csv", "xlsx"]
    action: Annotated[str | None, Field(max_length=64, pattern=ACTION_PATTERN)] = None
    outcome: AuditOutcome | None = None
    actor: Annotated[str | None, Field(max_length=MAX_TEXT_LENGTH, pattern=ACTOR_PATTERN)] = None
    department: Annotated[
        str | None, Field(max_length=MAX_TEXT_LENGTH, pattern=DEPARTMENT_PATTERN)
    ] = None
    occurred_from: Annotated[datetime | None, Field(alias="from")] = None
    occurred_to: Annotated[datetime | None, Field(alias="to")] = None


TOO_MANY_EVENTS = (
    f"More than {MAX_EXPORT_EVENTS} events match these filters. Narrow them to export a report."
)
MEDIA_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


# Super Admin only (docs/decisions/0036). Every matching event up to the cap,
# as a CSV or a genuine XLSX file built in memory and never stored. A report
# is recorded as audit.export before the file is returned; a refusal is
# recorded as denied and too many matches as failed, each committed alone
@router.post(
    "/events/export",
    responses={
        200: {
            "description": "The report file",
            "content": {media: {} for media in MEDIA_TYPES.values()},
        },
        403: {"model": ErrorResponse, "description": "Not a Super Admin"},
        422: {"description": "Invalid request or period, or too many matching events"},
        429: {"model": ErrorResponse, "description": "Too many reports in the last hour"},
    },
)
def export_audit_report(
    body: ExportRequest,
    actor_id: Annotated[str, Depends(get_active_user_id)],
    actor_role: Annotated[str | None, Depends(get_actor_role)],
    trail: Annotated[AuditTrail, Depends(get_audit_trail)],
    audit: Annotated[AuditLog, Depends(get_audit_log)],
    names: Annotated[ReportNames, Depends(get_report_names)],
    limiter: Annotated[ExportLimiter, Depends(get_export_limiter)],
    session: Annotated[Session, Depends(get_session)],
) -> Response:
    audit_filter = AuditFilter(
        action=body.action,
        outcome=body.outcome,
        actor_id=body.actor,
        department=body.department,
        occurred_from=body.occurred_from,
        occurred_to=body.occurred_to,
    )
    try:
        report = export_audit_events(trail, audit, names, limiter, actor_id, actor_role, audit_filter)
    except AuditAccessDenied:
        session.commit()
        raise HTTPException(
            status_code=403, detail="Audit access not allowed", headers=NO_STORE
        ) from None
    except ExportRateLimited as limited:
        raise HTTPException(
            status_code=429, detail="Report limit reached. Try again later.",
            headers={**NO_STORE, "Retry-After": str(int(limited.retry_after))},
        ) from None
    except InvalidAuditFilter as error:
        raise HTTPException(status_code=422, detail=str(error), headers=NO_STORE) from None
    except ExportTooLarge:
        session.commit()
        raise HTTPException(status_code=422, detail=TOO_MANY_EVENTS, headers=NO_STORE) from None

    content = to_csv(report) if body.format == "csv" else to_xlsx(report)
    # the success is committed before the file leaves: no report without
    # its audit record
    session.commit()
    filename = f"nexaknow-audit-report-{report.generated_at:%Y%m%d-%H%M}.{body.format}"
    return Response(
        content=content,
        media_type=MEDIA_TYPES[body.format],
        headers={
            **NO_STORE,
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Report-Events": str(len(report.events)),
        },
    )
