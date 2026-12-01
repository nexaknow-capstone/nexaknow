from dataclasses import dataclass
from datetime import UTC, datetime

from app.audit.application.list_audit_events import (
    SUPER_ADMIN,
    AuditAccessDenied,
    check_filter,
)
from app.audit.application.ports import (
    AuditFilter,
    AuditLog,
    AuditTrail,
    ExportLimiter,
    ReportLookups,
    ReportNames,
)
from app.audit.application.record_event import record_denial, record_failure, record_success
from app.audit.domain.events import AuditEvent

EXPORT_ACTION = "audit.export"
MAX_EXPORT_EVENTS = 10_000


class ExportRateLimited(Exception):
    def __init__(self, retry_after: float):
        super().__init__("Report limit reached")
        self.retry_after = retry_after


# more events match than one report may hold; never silently truncated
class ExportTooLarge(Exception):
    pass


# everything a report is made from; the file itself is written by an
# adapter (docs/decisions/0036)
@dataclass(frozen=True)
class AuditReport:
    events: list[AuditEvent]
    audit_filter: AuditFilter
    generated_at: datetime
    generated_by: str
    lookups: ReportLookups


# a Super Admin's report of the audit events matching a filter, every one of
# them up to MAX_EXPORT_EVENTS (specification sections 11 and 16, docs/
# decisions/0036). The role is checked first and a refusal is audited; then
# the per-user limit and the period. More matches than the cap are refused
# and audited as failed. A report is audited as a success before it is
# returned, so no report leaves without its record. Nothing is committed here
def export_audit_events(
    trail: AuditTrail,
    audit: AuditLog,
    names: ReportNames,
    limiter: ExportLimiter,
    actor_id: str,
    actor_role: str | None,
    audit_filter: AuditFilter,
    now: datetime | None = None,
) -> AuditReport:
    if actor_role != SUPER_ADMIN:
        record_denial(audit, actor_id, EXPORT_ACTION)
        raise AuditAccessDenied(actor_id)
    retry_after = limiter.check(actor_id)
    if retry_after:
        raise ExportRateLimited(retry_after)
    check_filter(audit_filter)

    # one more than the cap tells "exactly the cap" from "too many"
    events = trail.list_recent(audit_filter, MAX_EXPORT_EVENTS + 1)
    if len(events) > MAX_EXPORT_EVENTS:
        record_failure(audit, actor_id, EXPORT_ACTION)
        raise ExportTooLarge()

    lookups = names.lookups(actor_id)
    record_success(audit, actor_id, EXPORT_ACTION)
    return AuditReport(
        events=events,
        audit_filter=audit_filter,
        generated_at=now or datetime.now(UTC),
        generated_by=lookups.people.get(actor_id) or "Name unavailable",
        lookups=lookups,
    )
