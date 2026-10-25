from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from uuid import UUID

# the deletion lifecycle (docs/decisions/0020). Kept apart from the approval
# status so a restore returns exactly the status, review data and access
# rules the document had

MAX_REASON_LENGTH = 500
# an in_progress purge older than this is treated as interrupted (0020)
INTERRUPTED_AFTER = timedelta(minutes=30)


class InvalidReason(ValueError):
    pass


class DeletionNotAllowed(Exception):
    pass


class InvalidDeletionTransition(Exception):
    pass


class DeletionSource(Enum):
    DIRECT = "direct"
    REQUEST = "request"


class PurgeState(Enum):
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    FAILED = "failed"


# fixed, safe summaries; full details stay in internal logs (0020, approved 27)
class PurgeError(Enum):
    STORAGE_UNAVAILABLE = "storage_unavailable"
    VERIFICATION_FAILED = "verification_failed"
    LEDGER_UNAVAILABLE = "ledger_unavailable"
    DATABASE_ERROR = "database_error"


def check_reason(raw: str) -> str:
    reason = raw.strip()
    if not reason:
        raise InvalidReason("A reason is required")
    if len(reason) > MAX_REASON_LENGTH:
        raise InvalidReason("The reason is too long")
    return reason


# how a soft-deleted document stands. purge_after is the scheduled date,
# fixed when deleted; the attempt fields record what actually happened
@dataclass(frozen=True)
class Deletion:
    deleted_at: datetime
    deleted_by: str
    source: DeletionSource
    reason: str | None
    purge_after: datetime
    purge_state: PurgeState = PurgeState.SCHEDULED
    purge_requested_at: datetime | None = None
    purge_requested_by: str | None = None
    purge_reason: str | None = None
    purge_started_at: datetime | None = None
    purge_attempts: int = 0
    last_purge_attempt_at: datetime | None = None
    last_purge_error: PurgeError | None = None

    def __post_init__(self) -> None:
        if self.source is DeletionSource.DIRECT and not self.reason:
            raise ValueError("A direct deletion needs a reason")
        if (self.purge_requested_at is None) != (self.purge_requested_by is None):
            raise ValueError("An early purge request needs a time and a requester")
        if self.purge_state is not PurgeState.SCHEDULED and self.purge_started_at is None:
            raise ValueError("A started purge needs a start time")

    # restore is allowed only before the irreversible phase (approved 9, 22)
    @property
    def restorable(self) -> bool:
        return self.purge_state is PurgeState.SCHEDULED

    # due for the worker: scheduled and past its date or ordered early,
    # failed (retried without limit), or in_progress but interrupted
    def is_due(self, now: datetime) -> bool:
        if self.purge_state is PurgeState.SCHEDULED:
            return self.purge_after <= now or self.purge_requested_at is not None
        if self.purge_state is PurgeState.FAILED:
            return True
        return (
            self.last_purge_attempt_at is not None
            and self.last_purge_attempt_at <= now - INTERRUPTED_AFTER
        )


class RequestStatus(Enum):
    PENDING = "pending"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    APPROVED = "approved"


class RequestResolution(Enum):
    EXPLICIT = "explicit"
    DIRECT_DELETE = "direct_delete"


# a Manager's request to delete a document of their department (0020)
@dataclass(frozen=True)
class DeletionRequest:
    id: UUID
    document_id: UUID
    requested_by: str
    requested_at: datetime
    reason: str
    status: RequestStatus = RequestStatus.PENDING
    resolution: RequestResolution | None = None
    decided_by: str | None = None
    decided_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.reason or len(self.reason) > MAX_REASON_LENGTH:
            raise ValueError("A deletion request needs a reason of 1-500 characters")
        if (self.status is RequestStatus.APPROVED) != (self.resolution is not None):
            raise ValueError("Only an approved request has a resolution")

    def close(self, status: RequestStatus, by: str, now: datetime,
              resolution: RequestResolution | None = None) -> "DeletionRequest":
        if self.status is not RequestStatus.PENDING:
            raise InvalidDeletionTransition(self.status.value)
        return DeletionRequest(
            self.id, self.document_id, self.requested_by, self.requested_at, self.reason,
            status, resolution, by, now,
        )
