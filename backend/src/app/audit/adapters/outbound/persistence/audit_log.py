from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.mappers import event_to_record
from app.audit.domain.events import AuditEvent


# implements the AuditLog port with SQLAlchemy; it never commits, so an
# audit event shares the transaction of the change it records
class SqlAlchemyAuditLog:
    def __init__(self, session: Session):
        self._session = session

    def record(self, event: AuditEvent) -> None:
        self._session.add(event_to_record(event))
