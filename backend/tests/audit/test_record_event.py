from datetime import UTC, datetime, timedelta

from app.audit.application.record_event import (
    record_denial,
    record_event,
    record_success,
)
from app.audit.domain.events import AuditOutcome



def test_event_is_recorded_with_the_given_details(fake_audit_log):
    audit_log = fake_audit_log

    event = record_event(
        audit_log, "user_admin", "user.provisioned", AuditOutcome.SUCCESS, "user_new"
    )

    assert audit_log.events == [event]
    assert (event.actor_id, event.action, event.outcome, event.target_id) == (
        "user_admin",
        "user.provisioned",
        AuditOutcome.SUCCESS,
        "user_new",
    )


def test_event_time_is_set_to_now_in_utc(fake_audit_log):
    event = record_event(fake_audit_log, "user_admin", "user.provisioned", AuditOutcome.DENIED)

    assert event.occurred_at.tzinfo == UTC
    assert datetime.now(UTC) - event.occurred_at < timedelta(seconds=5)


def test_each_event_gets_its_own_id(fake_audit_log):
    audit_log = fake_audit_log

    first = record_event(audit_log, "user_admin", "user.provisioned", AuditOutcome.SUCCESS)
    second = record_event(audit_log, "user_admin", "user.provisioned", AuditOutcome.SUCCESS)

    assert first.id != second.id


def test_record_success_records_a_successful_event(fake_audit_log):
    event = record_success(fake_audit_log, "user_admin", "user.provision", "user_new")

    assert fake_audit_log.events == [event]
    assert event.outcome is AuditOutcome.SUCCESS
    assert event.target_id == "user_new"


def test_record_denial_records_a_denied_event(fake_audit_log):
    event = record_denial(fake_audit_log, "user_manager", "user.provision", "user_new")

    assert fake_audit_log.events == [event]
    assert event.outcome is AuditOutcome.DENIED
    assert event.actor_id == "user_manager"
