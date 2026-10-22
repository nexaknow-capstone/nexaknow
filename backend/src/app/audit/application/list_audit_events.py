from app.audit.application.ports import AuditLog, AuditTrail
from app.audit.application.record_event import record_denial
from app.audit.domain.events import AuditEvent, AuditOutcome

READ_ACTION = "audit.read"
MAX_EVENTS = 200
SUPER_ADMIN = "super_admin"


class AuditAccessDenied(Exception):
    def __init__(self, actor_id: str):
        super().__init__("Audit access not allowed")
        self.actor_id = actor_id


# Super Admin reads the audit trail (specification section 16,
# docs/decisions/0019). actor_role is the caller's role from Identity, or
# None when the verified Clerk user is not provisioned. Every refusal is
# audited; successful reads are not. Nothing is committed here
def list_audit_events(
    trail: AuditTrail,
    audit: AuditLog,
    actor_id: str,
    actor_role: str | None,
    action: str | None = None,
    outcome: AuditOutcome | None = None,
    limit: int = MAX_EVENTS,
) -> list[AuditEvent]:
    if actor_role != SUPER_ADMIN:
        record_denial(audit, actor_id, READ_ACTION)
        raise AuditAccessDenied(actor_id)
    if not 1 <= limit <= MAX_EVENTS:
        raise ValueError(f"limit must be between 1 and {MAX_EVENTS}")
    return trail.list_recent(action, outcome, limit)
