from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID


# failed: an attempted operation that could not complete, such as a purge
# that will be retried (docs/decisions/0020)
class AuditOutcome(Enum):
    SUCCESS = "success"
    DENIED = "denied"
    FAILED = "failed"


# an immutable record of who did what, to what, when, and with what result;
# audit events are only ever added, never changed
@dataclass(frozen=True)
class AuditEvent:
    id: UUID
    occurred_at: datetime
    actor_id: str
    action: str
    outcome: AuditOutcome
    target_id: str | None = None

    def __post_init__(self) -> None:
        if not self.actor_id or not self.action:
            raise ValueError("Audit events need an actor and an action")
        # a timestamp without a timezone is ambiguous as evidence
        if self.occurred_at.tzinfo is None:
            raise ValueError("Audit event time must be timezone-aware")
