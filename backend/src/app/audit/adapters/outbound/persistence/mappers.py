from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.audit.domain.events import AuditEvent


def event_to_record(event: AuditEvent) -> AuditEventRecord:
    return AuditEventRecord(
        id=event.id,
        occurred_at=event.occurred_at,
        actor_id=event.actor_id,
        action=event.action,
        outcome=event.outcome.value,
        target_id=event.target_id,
    )
