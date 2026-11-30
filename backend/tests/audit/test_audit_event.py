from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.audit.domain.events import AuditEvent, AuditOutcome

NOW = datetime(2026, 10, 5, 12, 0, tzinfo=UTC)


def make_event(**changes) -> AuditEvent:
    fields = dict(
        id=uuid4(),
        occurred_at=NOW,
        actor_id="user_admin",
        action="user.provisioned",
        outcome=AuditOutcome.SUCCESS,
        target_id="user_new",
    )
    return AuditEvent(**(fields | changes))


def test_event_without_actor_is_rejected():
    with pytest.raises(ValueError):
        make_event(actor_id="")


def test_event_without_action_is_rejected():
    with pytest.raises(ValueError):
        make_event(action="")


def test_event_time_without_timezone_is_rejected():
    with pytest.raises(ValueError):
        make_event(occurred_at=datetime(2026, 10, 5, 12, 0))


def test_event_without_target_is_allowed():
    assert make_event(target_id=None).target_id is None


# docs/decisions/0035: a department is recorded when the actor has one;
# None means it was not recorded, never an empty name
def test_event_without_a_department_is_allowed():
    assert make_event().department is None
    assert make_event(department="finance").department == "finance"


def test_event_with_an_empty_department_is_rejected():
    with pytest.raises(ValueError):
        make_event(department="")


def test_event_cannot_be_changed_after_creation():
    event = make_event()

    with pytest.raises(FrozenInstanceError):
        event.outcome = AuditOutcome.DENIED
