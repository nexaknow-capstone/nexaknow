from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.audit.domain.events import AuditEvent, AuditOutcome


def event_to_record(event: AuditEvent) -> AuditEventRecord:
    return AuditEventRecord(
        id=event.id,
        occurred_at=event.occurred_at,
        actor_id=event.actor_id,
        action=event.action,
        outcome=event.outcome.value,
        target_id=event.target_id,
        department=event.department,
    )


# AuditOutcome and AuditEvent reject unknown outcomes and missing values, so
# a corrupted row is never returned as evidence
def record_to_event(record: AuditEventRecord) -> AuditEvent:
    return AuditEvent(
        id=record.id,
        occurred_at=record.occurred_at,
        actor_id=record.actor_id,
        action=record.action,
        outcome=AuditOutcome(record.outcome),
        target_id=record.target_id,
        department=record.department,
    )
