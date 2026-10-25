from datetime import UTC, datetime
from uuid import uuid4

from app.audit.application.ports import AuditLog
from app.audit.domain.events import AuditEvent, AuditOutcome


# the entry point other modules use to audit a sensitive action; the event
# gets a unique id and the current UTC time here, not from the caller
def record_event(
    audit_log: AuditLog,
    actor_id: str,
    action: str,
    outcome: AuditOutcome,
    target_id: str | None = None,
) -> AuditEvent:
    event = AuditEvent(
        id=uuid4(),
        occurred_at=datetime.now(UTC),
        actor_id=actor_id,
        action=action,
        outcome=outcome,
        target_id=target_id,
    )
    audit_log.record(event)
    return event


# the contract for other modules: they state what happened, without
# depending on the Audit domain's outcome type
def record_success(
    audit_log: AuditLog, actor_id: str, action: str, target_id: str | None = None
) -> AuditEvent:
    return record_event(audit_log, actor_id, action, AuditOutcome.SUCCESS, target_id)


def record_denial(
    audit_log: AuditLog, actor_id: str, action: str, target_id: str | None = None
) -> AuditEvent:
    return record_event(audit_log, actor_id, action, AuditOutcome.DENIED, target_id)


def record_failure(
    audit_log: AuditLog, actor_id: str, action: str, target_id: str | None = None
) -> AuditEvent:
    return record_event(audit_log, actor_id, action, AuditOutcome.FAILED, target_id)
