from app.audit.application.ports import AuditFilter, AuditLog, AuditTrail
from app.audit.application.record_event import record_denial
from app.audit.domain.events import AuditEvent

READ_ACTION = "audit.read"
MAX_EVENTS = 200
SUPER_ADMIN = "super_admin"


class AuditAccessDenied(Exception):
    def __init__(self, actor_id: str):
        super().__init__("Audit access not allowed")
        self.actor_id = actor_id


# a period that cannot be applied exactly: a time without a timezone is
# ambiguous as evidence, and an empty or reversed period matches nothing by
# mistake. Fixed messages, never input
class InvalidAuditFilter(ValueError):
    pass


def check_filter(audit_filter: AuditFilter) -> None:
    for moment in (audit_filter.occurred_from, audit_filter.occurred_to):
        if moment is not None and moment.tzinfo is None:
            raise InvalidAuditFilter("from and to need a timezone")
    start, end = audit_filter.occurred_from, audit_filter.occurred_to
    if start is not None and end is not None and start >= end:
        raise InvalidAuditFilter("from must be before to")


# Super Admin reads the audit trail (specification section 16,
# docs/decisions/0019, 0035). actor_role is the caller's role from Identity,
# or None when the verified Clerk user is not provisioned. The role is
# checked first, so a refused caller is audited whatever the filter. Every
# refusal is audited; successful reads are not. Nothing is committed here
def list_audit_events(
    trail: AuditTrail,
    audit: AuditLog,
    actor_id: str,
    actor_role: str | None,
    audit_filter: AuditFilter | None = None,
    limit: int = MAX_EVENTS,
) -> list[AuditEvent]:
    if actor_role != SUPER_ADMIN:
        record_denial(audit, actor_id, READ_ACTION)
        raise AuditAccessDenied(actor_id)
    if not 1 <= limit <= MAX_EVENTS:
        raise ValueError(f"limit must be between 1 and {MAX_EVENTS}")
    audit_filter = audit_filter or AuditFilter()
    check_filter(audit_filter)
    return trail.list_recent(audit_filter, limit)
