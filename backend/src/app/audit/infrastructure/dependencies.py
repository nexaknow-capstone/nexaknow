from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.audit_log import SqlAlchemyAuditLog
from app.audit.adapters.outbound.persistence.audit_trail import SqlAlchemyAuditTrail
from app.audit.application.ports import AuditLog, AuditTrail
from app.shared.infrastructure.request_session import get_session


# wiring: the AuditLog port is implemented by the SQLAlchemy adapter, on the
# request's session. FastAPI reuses one session per request, so audit events
# share the transaction of the change they record
def get_audit_log(session: Annotated[Session, Depends(get_session)]) -> AuditLog:
    return SqlAlchemyAuditLog(session)


def get_audit_trail(session: Annotated[Session, Depends(get_session)]) -> AuditTrail:
    return SqlAlchemyAuditTrail(session)
