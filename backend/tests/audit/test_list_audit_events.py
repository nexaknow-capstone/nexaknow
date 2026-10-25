from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.audit.application.list_audit_events import (
    MAX_EVENTS,
    AuditAccessDenied,
    list_audit_events,
)
from app.audit.domain.events import AuditEvent, AuditOutcome

# fake_audit_log comes from tests/conftest.py


class FakeAuditTrail:
    def __init__(self, *events: AuditEvent):
        self.events = list(events)
        self.queries: list[tuple] = []

    def list_recent(self, action, outcome, limit):
        self.queries.append((action, outcome, limit))
        return self.events[:limit]


EVENT = AuditEvent(
    uuid4(), datetime(2026, 10, 22, 9, 0, tzinfo=UTC), "user_admin", "document.approve",
    AuditOutcome.SUCCESS, "doc-1",
)


def test_super_admin_reads_the_trail_without_a_new_event(fake_audit_log):
    trail = FakeAuditTrail(EVENT)

    events = list_audit_events(trail, fake_audit_log, "user_admin", "super_admin")

    assert events == [EVENT]
    assert trail.queries == [(None, None, MAX_EVENTS)]
    assert fake_audit_log.events == []


def test_filters_and_limit_are_passed_to_the_trail(fake_audit_log):
    trail = FakeAuditTrail(EVENT)

    list_audit_events(
        trail, fake_audit_log, "user_admin", "super_admin",
        action="document.approve", outcome=AuditOutcome.DENIED, limit=5,
    )

    assert trail.queries == [("document.approve", AuditOutcome.DENIED, 5)]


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
