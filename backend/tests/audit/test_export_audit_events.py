from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

import app.audit.application.export_audit_events as export_module
from app.audit.application.export_audit_events import (
    EXPORT_ACTION,
    MAX_EXPORT_EVENTS,
    ExportRateLimited,
    ExportTooLarge,
    export_audit_events,
)
from app.audit.application.list_audit_events import AuditAccessDenied, InvalidAuditFilter
from app.audit.application.ports import AuditFilter, ReportLookups
from app.audit.domain.events import AuditEvent, AuditOutcome

# the report use case (docs/decisions/0036) with test doubles;
# fake_audit_log comes from tests/conftest.py

NOW = datetime(2026, 11, 30, 18, 5, tzinfo=UTC)
LOOKUPS = ReportLookups(people={"user_admin": "Alex Reyes"}, documents={}, deleted_documents={})


def event(minute: int) -> AuditEvent:
    return AuditEvent(uuid4(), NOW - timedelta(minutes=minute), "user_admin", "document.upload", AuditOutcome.SUCCESS)


class Trail:
    def __init__(self, count: int):
        self.events = [event(minute) for minute in range(count)]
        self.queries: list[tuple] = []

    def list_recent(self, audit_filter, limit):
        self.queries.append((audit_filter, limit))
        return self.events[:limit]


class Names:
    def __init__(self, lookups=LOOKUPS):
        self.lookups_for, self.result = [], lookups

    def lookups(self, actor_id):
        self.lookups_for.append(actor_id)
        return self.result


class Limiter:
    def __init__(self, retry_after: float = 0.0):
        self.retry_after, self.checked = retry_after, []

    def check(self, key):
        self.checked.append(key)
        return self.retry_after


def export(fake_audit_log, trail=None, names=None, limiter=None, role="super_admin", audit_filter=None):
    return export_audit_events(
        trail or Trail(3), fake_audit_log, names or Names(), limiter or Limiter(),
        "user_admin", role, audit_filter or AuditFilter(), NOW,
    )


def recorded(fake_audit_log):
    return [(e.actor_id, e.action, e.outcome, e.target_id) for e in fake_audit_log.events]


def test_a_super_admin_gets_every_matching_event_and_the_export_is_audited(fake_audit_log):
    trail, names = Trail(3), Names()
    applied = AuditFilter(action="document.upload", department="it")

    report = export(fake_audit_log, trail=trail, names=names, audit_filter=applied)

    assert report.events == trail.events
    assert report.audit_filter == applied
    assert (report.generated_at, report.generated_by, report.lookups) == (NOW, "Alex Reyes", LOOKUPS)
    # every match up to the cap, read in one query; names read once
    assert trail.queries == [(applied, MAX_EXPORT_EVENTS + 1)]
    assert names.lookups_for == ["user_admin"]
    assert recorded(fake_audit_log) == [("user_admin", EXPORT_ACTION, AuditOutcome.SUCCESS, None)]


@pytest.mark.parametrize("role", ["manager", "employee", None])
def test_anyone_else_is_refused_and_audited_before_anything_is_read_or_counted(fake_audit_log, role):
    trail, names, limiter = Trail(3), Names(), Limiter()

    with pytest.raises(AuditAccessDenied):
        export(fake_audit_log, trail=trail, names=names, limiter=limiter, role=role)

    assert recorded(fake_audit_log) == [("user_admin", EXPORT_ACTION, AuditOutcome.DENIED, None)]
    assert (trail.queries, names.lookups_for, limiter.checked) == ([], [], [])


# a limited request is not audited, so a flood of requests cannot flood the
# audit log; nothing is read
def test_over_the_limit_nothing_is_read_or_recorded(fake_audit_log):
    trail = Trail(3)

    with pytest.raises(ExportRateLimited) as limited:
        export(fake_audit_log, trail=trail, limiter=Limiter(retry_after=120))

    assert limited.value.retry_after == 120
    assert trail.queries == []
    assert fake_audit_log.events == []


def test_an_invalid_period_is_refused_without_a_record(fake_audit_log):
    trail = Trail(3)

    with pytest.raises(InvalidAuditFilter):
        export(fake_audit_log, trail=trail, audit_filter=AuditFilter(occurred_from=datetime(2026, 11, 1)))

    assert trail.queries == []
    assert fake_audit_log.events == []


# never truncated: one more than the cap is refused, and audited as failed
def test_more_events_than_the_cap_are_refused_and_audited_as_failed(fake_audit_log, monkeypatch):
    monkeypatch.setattr(export_module, "MAX_EXPORT_EVENTS", 5)
    names = Names()

    with pytest.raises(ExportTooLarge):
        export(fake_audit_log, trail=Trail(6), names=names)

    assert recorded(fake_audit_log) == [("user_admin", EXPORT_ACTION, AuditOutcome.FAILED, None)]
    assert names.lookups_for == []


def test_exactly_the_cap_is_exported(fake_audit_log, monkeypatch):
    monkeypatch.setattr(export_module, "MAX_EXPORT_EVENTS", 5)

    report = export(fake_audit_log, trail=Trail(5))

    assert len(report.events) == 5
    assert recorded(fake_audit_log)[0][2] is AuditOutcome.SUCCESS


def test_an_empty_result_is_still_a_report(fake_audit_log):
    report = export(fake_audit_log, trail=Trail(0))

    assert report.events == []
    assert recorded(fake_audit_log)[0][2] is AuditOutcome.SUCCESS


def test_a_generator_without_a_name_is_not_shown_by_id(fake_audit_log):
    nameless = ReportLookups(people={"user_admin": None}, documents={}, deleted_documents={})

    report = export(fake_audit_log, names=Names(nameless))

    assert report.generated_by == "Name unavailable"
