from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.mappers import record_to_event
from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.audit.application.ports import AuditFilter
from app.audit.domain.events import AuditEvent


# implements the AuditTrail port: read-only queries on audit_events. Every
# filter is applied in the query, before the limit, so the newest matching
# events are returned and nothing else leaves the database
class SqlAlchemyAuditTrail:
    def __init__(self, session: Session):
        self._session = session

    def list_recent(self, audit_filter: AuditFilter, limit: int) -> list[AuditEvent]:
        # id breaks ties between events recorded in the same instant, so
        # the order is stable from one request to the next
        query = select(AuditEventRecord).order_by(
            AuditEventRecord.occurred_at.desc(), AuditEventRecord.id.desc()
        )
        if audit_filter.action is not None:
            query = query.where(AuditEventRecord.action == audit_filter.action)
        if audit_filter.outcome is not None:
            query = query.where(AuditEventRecord.outcome == audit_filter.outcome.value)
        if audit_filter.actor_id is not None:
            query = query.where(AuditEventRecord.actor_id == audit_filter.actor_id)
        # events without a recorded department (NULL) never match one
        if audit_filter.department is not None:
            query = query.where(AuditEventRecord.department == audit_filter.department)
        if audit_filter.occurred_from is not None:
            query = query.where(AuditEventRecord.occurred_at >= audit_filter.occurred_from)
        if audit_filter.occurred_to is not None:
            query = query.where(AuditEventRecord.occurred_at < audit_filter.occurred_to)
        return [record_to_event(r) for r in self._session.scalars(query.limit(limit))]
