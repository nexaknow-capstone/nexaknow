from typing import Protocol

from app.audit.domain.events import AuditEvent, AuditOutcome


# append-only: the application can add audit events but never change or
# delete them
class AuditLog(Protocol):
    def record(self, event: AuditEvent) -> None: ...


# read access, kept apart from AuditLog so the write side stays append-only
# and use cases that only record events cannot read them (docs/decisions/0019).
# Newest first; at most `limit` events; None filters match everything
class AuditTrail(Protocol):
    def list_recent(
        self, action: str | None, outcome: AuditOutcome | None, limit: int
    ) -> list[AuditEvent]: ...
