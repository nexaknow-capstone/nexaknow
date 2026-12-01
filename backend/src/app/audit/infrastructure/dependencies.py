from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.directory.report_names import ApplicationReportNames
from app.audit.adapters.outbound.persistence.audit_log import SqlAlchemyAuditLog
from app.audit.adapters.outbound.persistence.audit_trail import SqlAlchemyAuditTrail
from app.audit.application.ports import AuditLog, AuditTrail, ExportLimiter, ReportNames
from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
)
from app.identity.adapters.outbound.persistence.user_repository import SqlAlchemyUserRepository
from app.identity.application.ports import ContactDirectory
from app.identity.infrastructure.dependencies import get_contact_directory
from app.shared.infrastructure.rate_limit import SlidingWindowLimiter
from app.shared.infrastructure.request_session import get_session


# wiring: the AuditLog port is implemented by the SQLAlchemy adapter, on the
# request's session. FastAPI reuses one session per request, so audit events
# share the transaction of the change they record
def get_audit_log(session: Annotated[Session, Depends(get_session)]) -> AuditLog:
    return SqlAlchemyAuditLog(session)


def get_audit_trail(session: Annotated[Session, Depends(get_session)]) -> AuditTrail:
    return SqlAlchemyAuditTrail(session)


# the lists a report names people and documents from, read through the
# Identity and Documents application functions (docs/decisions/0036)
def get_report_names(
    session: Annotated[Session, Depends(get_session)],
    directory: Annotated[ContactDirectory, Depends(get_contact_directory)],
) -> ReportNames:
    return ApplicationReportNames(
        SqlAlchemyUserRepository(session), directory, SqlAlchemyDocumentRepository(session),
        SqlAlchemyAuditLog(session),
    )


EXPORTS_PER_HOUR = 10
_EXPORT_LIMITER: SlidingWindowLimiter | None = None


# one limiter per process, as for Copilot questions; with several backend
# instances each counts its own exports (FUTURE_DECISIONS FD-12)
def get_export_limiter() -> ExportLimiter:
    global _EXPORT_LIMITER
    if _EXPORT_LIMITER is None:
        _EXPORT_LIMITER = SlidingWindowLimiter(limit=EXPORTS_PER_HOUR, window_seconds=3600)
    return _EXPORT_LIMITER
