from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.audit.domain.events import AuditEvent, AuditOutcome


# append-only: the application can add audit events but never change or
# delete them
class AuditLog(Protocol):
    def record(self, event: AuditEvent) -> None: ...


# what the audit trail is filtered by (docs/decisions/0035); None matches
# everything. occurred_from is included and occurred_to is not, and both are
# timezone-aware. department matches only events that recorded one, so
# events from before departments were recorded never match a department
@dataclass(frozen=True)
class AuditFilter:
    action: str | None = None
    outcome: AuditOutcome | None = None
    actor_id: str | None = None
    department: str | None = None
    occurred_from: datetime | None = None
    occurred_to: datetime | None = None


# read access, kept apart from AuditLog so the write side stays append-only
# and use cases that only record events cannot read them (docs/decisions/0019).
# Newest first; at most `limit` events
class AuditTrail(Protocol):
    def list_recent(self, audit_filter: AuditFilter, limit: int) -> list[AuditEvent]: ...


# the department an actor belongs to when an event is recorded, from
# Identity (docs/decisions/0035); None for an actor without an account
class ActorDirectory(Protocol):
    def department_of(self, actor_id: str) -> str | None: ...


# what a report can name, read once per report from what a Super Admin can
# already see (docs/decisions/0036): people by user id (None when a listed
# user has no name), and active and soft-deleted documents by id
@dataclass(frozen=True)
class ReportLookups:
    people: dict[str, str | None]
    documents: dict[str, str]
    deleted_documents: dict[str, str]


class ReportNames(Protocol):
    def lookups(self, actor_id: str) -> ReportLookups: ...


# a per-user limit on report exports; 0 when allowed (and counted),
# otherwise the seconds until the next export is allowed
class ExportLimiter(Protocol):
    def check(self, key: str) -> float: ...
