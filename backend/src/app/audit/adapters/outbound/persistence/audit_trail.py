from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.mappers import record_to_event
from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.audit.domain.events import AuditEvent, AuditOutcome


# implements the AuditTrail port: read-only queries on audit_events
class SqlAlchemyAuditTrail:
    def __init__(self, session: Session):
        self._session = session

    def list_recent(
        self, action: str | None, outcome: AuditOutcome | None, limit: int
    ) -> list[AuditEvent]:
        # id breaks ties between events recorded in the same instant, so
        # the order is stable from one request to the next
        query = select(AuditEventRecord).order_by(
            AuditEventRecord.occurred_at.desc(), AuditEventRecord.id.desc()
        )
        if action is not None:
            query = query.where(AuditEventRecord.action == action)
        if outcome is not None:
            query = query.where(AuditEventRecord.outcome == outcome.value)
        return [record_to_event(r) for r in self._session.scalars(query.limit(limit))]
