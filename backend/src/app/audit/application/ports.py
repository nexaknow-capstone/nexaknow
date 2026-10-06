from typing import Protocol

from app.audit.domain.events import AuditEvent


# append-only: the application can add audit events but never change or
# delete them
class AuditLog(Protocol):
    def record(self, event: AuditEvent) -> None: ...
