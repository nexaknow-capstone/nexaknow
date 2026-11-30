from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.audit.application.list_audit_events import (
    MAX_EVENTS,
    AuditAccessDenied,
    InvalidAuditFilter,
    list_audit_events,
)
from app.audit.application.ports import AuditFilter
from app.audit.domain.events import AuditEvent, AuditOutcome

# fake_audit_log comes from tests/conftest.py


class FakeAuditTrail:
    def __init__(self, *events: AuditEvent):
        self.events = list(events)
        self.queries: list[tuple] = []

    def list_recent(self, audit_filter, limit):
        self.queries.append((audit_filter, limit))
        return self.events[:limit]


EVENT = AuditEvent(
    uuid4(), datetime(2026, 10, 22, 9, 0, tzinfo=UTC), "user_admin", "document.approve",
    AuditOutcome.SUCCESS, "doc-1",
)
NOV_1 = datetime(2026, 11, 1, tzinfo=UTC)
NOV_2 = datetime(2026, 11, 2, tzinfo=UTC)


def test_super_admin_reads_the_trail_without_a_new_event(fake_audit_log):
    trail = FakeAuditTrail(EVENT)

    events = list_audit_events(trail, fake_audit_log, "user_admin", "super_admin")

    assert events == [EVENT]
    assert trail.queries == [(AuditFilter(), MAX_EVENTS)]
    assert fake_audit_log.events == []


def test_filters_and_limit_are_passed_to_the_trail(fake_audit_log):
    trail = FakeAuditTrail(EVENT)
    audit_filter = AuditFilter(
        action="document.approve", outcome=AuditOutcome.DENIED, actor_id="user_manager",
        department="finance", occurred_from=NOV_1, occurred_to=NOV_2,
    )

    list_audit_events(trail, fake_audit_log, "user_admin", "super_admin", audit_filter, limit=5)

    assert trail.queries == [(audit_filter, 5)]


@pytest.mark.parametrize("role", ["manager", "employee", "auditor", None])
def test_anyone_else_is_refused_and_the_attempt_is_audited(fake_audit_log, role):
    trail = FakeAuditTrail(EVENT)

    with pytest.raises(AuditAccessDenied):
        list_audit_events(trail, fake_audit_log, "user_x", role)

    assert trail.queries == []
    [denial] = fake_audit_log.events
    assert (denial.actor_id, denial.action, denial.outcome, denial.target_id) == (
        "user_x", "audit.read", AuditOutcome.DENIED, None
    )


@pytest.mark.parametrize("limit", [0, MAX_EVENTS + 1])
def test_limit_outside_the_maximum_is_refused(fake_audit_log, limit):
    with pytest.raises(ValueError):
        list_audit_events(FakeAuditTrail(), fake_audit_log, "user_admin", "super_admin", limit=limit)


# a period without a timezone is ambiguous as evidence; an empty or
# reversed one would silently match nothing
@pytest.mark.parametrize(
    "audit_filter",
    [
        AuditFilter(occurred_from=datetime(2026, 11, 1)),
        AuditFilter(occurred_to=datetime(2026, 11, 1)),
        AuditFilter(occurred_from=NOV_2, occurred_to=NOV_1),
        AuditFilter(occurred_from=NOV_1, occurred_to=NOV_1),
    ],
    ids=["naive-from", "naive-to", "reversed", "empty"],
)
def test_an_invalid_period_is_refused_before_anything_is_read(fake_audit_log, audit_filter):
    trail = FakeAuditTrail(EVENT)

    with pytest.raises(InvalidAuditFilter):
        list_audit_events(trail, fake_audit_log, "user_admin", "super_admin", audit_filter)

    assert trail.queries == []
    assert fake_audit_log.events == []


# the role comes first: a refused caller is audited whatever the filter
def test_a_refused_caller_is_audited_even_with_an_invalid_period(fake_audit_log):
    with pytest.raises(AuditAccessDenied):
        list_audit_events(
            FakeAuditTrail(), fake_audit_log, "user_x", "manager",
            AuditFilter(occurred_from=NOV_2, occurred_to=NOV_1),
        )

    assert [e.action for e in fake_audit_log.events] == ["audit.read"]
