from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.documents.adapters.outbound.persistence.mappers import (
    document_to_record,
    record_to_document,
)
from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
)
from app.documents.domain.documents import StoredFile, submit_document

MANAGER = Principal("user_manager", ActorRole.MANAGER, "finance")
SUPER_ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
RULES = (
    AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "finance"),
    AccessRule(RuleEffect.DENY, SubjectType.USER, "user_intern"),
    AccessRule(RuleEffect.ALLOW, SubjectType.ROLE, "manager"),
)
NOW = datetime(2026, 10, 15, 9, 0, tzinfo=UTC)


def pending():
    file = StoredFile("budget.pdf", "application/pdf", 2048, "e" * 64, "key-1")
    return submit_document(MANAGER, uuid4(), file, "finance", RULES, NOW)


def test_pending_document_survives_round_trip():
    document = pending()

    assert record_to_document(document_to_record(document)) == document


def test_reviewed_document_survives_round_trip():
    document = pending().approve(SUPER_ADMIN, NOW)

    assert record_to_document(document_to_record(document)) == document


def test_rules_are_stored_as_text_with_their_order():
    record = document_to_record(pending())

    assert [
        (r.position, r.effect, r.subject_type, r.subject_value) for r in record.access_rules
    ] == [
        (0, "allow", "department", "finance"),
        (1, "deny", "user", "user_intern"),
        (2, "allow", "role", "manager"),
    ]
    assert record.status == "pending_approval"


def test_rules_are_read_back_in_position_order():
    record = document_to_record(pending())
    record.access_rules.reverse()

    assert record_to_document(record).access_rules == RULES


@pytest.mark.parametrize(
    ("field", "value"),
    [("status", "archived"), ("sha256", "short")],
)
def test_invalid_stored_values_are_rejected(field, value):
    record = document_to_record(pending())
    setattr(record, field, value)

    with pytest.raises(ValueError):
        record_to_document(record)


def test_invalid_stored_rule_is_rejected():
    record = document_to_record(pending())
    record.access_rules[0].effect = "maybe"

    with pytest.raises(ValueError):
        record_to_document(record)
