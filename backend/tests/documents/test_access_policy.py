import pytest

from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
    can_view,
    rule_within_manager_scope,
)

ALICE = Principal(user_id="user_alice", role=ActorRole.EMPLOYEE, department="finance")


def allow(subject_type: SubjectType, value: str) -> AccessRule:
    return AccessRule(RuleEffect.ALLOW, subject_type, value)


def deny(subject_type: SubjectType, value: str) -> AccessRule:
    return AccessRule(RuleEffect.DENY, subject_type, value)


def test_no_rules_means_no_access():
    assert not can_view([], ALICE)


@pytest.mark.parametrize(
    "rule",
    [
        allow(SubjectType.DEPARTMENT, "finance"),
        allow(SubjectType.ROLE, "employee"),
        allow(SubjectType.USER, "user_alice"),
    ],
)
def test_matching_allow_rule_grants_access(rule):
    assert can_view([rule], ALICE)


@pytest.mark.parametrize(
    "rule",
    [
        allow(SubjectType.DEPARTMENT, "hr"),
        allow(SubjectType.ROLE, "manager"),
        allow(SubjectType.USER, "user_bob"),
    ],
)
def test_allow_rule_for_someone_else_grants_nothing(rule):
    assert not can_view([rule], ALICE)


@pytest.mark.parametrize(
    "deny_rule",
    [
        deny(SubjectType.USER, "user_alice"),
        deny(SubjectType.DEPARTMENT, "finance"),
        deny(SubjectType.ROLE, "employee"),
    ],
)
def test_explicit_deny_overrides_broader_allow(deny_rule):
    rules = [allow(SubjectType.DEPARTMENT, "finance"), deny_rule]

    assert not can_view(rules, ALICE)


def test_deny_for_someone_else_does_not_affect_access():
    rules = [allow(SubjectType.DEPARTMENT, "finance"), deny(SubjectType.USER, "user_bob")]

    assert can_view(rules, ALICE)


def test_deny_rule_alone_grants_nothing():
    assert not can_view([deny(SubjectType.USER, "user_bob")], ALICE)


def test_rule_without_subject_is_rejected():
    with pytest.raises(ValueError):
        allow(SubjectType.DEPARTMENT, "")


def test_role_rule_with_unknown_role_is_rejected():
    with pytest.raises(ValueError):
        allow(SubjectType.ROLE, "owner")


# Managers propose rules only for their own department and its users


@pytest.mark.parametrize(
    ("rule", "subject_department", "expected"),
    [
        (allow(SubjectType.DEPARTMENT, "finance"), None, True),
        (deny(SubjectType.DEPARTMENT, "finance"), None, True),
        (allow(SubjectType.DEPARTMENT, "hr"), None, False),
        (allow(SubjectType.USER, "user_ana"), "finance", True),
        (deny(SubjectType.USER, "user_ana"), "finance", True),
        (allow(SubjectType.USER, "user_hr"), "hr", False),
        (allow(SubjectType.USER, "user_unknown"), None, False),
        (allow(SubjectType.ROLE, "employee"), None, False),
    ],
)
def test_manager_rule_scope(rule, subject_department, expected):
    assert rule_within_manager_scope(rule, "finance", subject_department) is expected


# Identity normalises a user's department to lowercase (identity/domain/users.py),
# but access rule subject values are only trimmed, so the two sides can disagree
# on case. docs/runbooks/demo-account-provisioning.md states that "Finance" and
# "finance" are the same department; these hold the code to that.


def test_allow_rule_matches_department_whatever_its_case():
    assert can_view([allow(SubjectType.DEPARTMENT, "Finance")], ALICE)


def test_deny_rule_denies_whatever_its_case():
    # the serious direction. A deny rule that fails to match fails OPEN:
    # it never reaches `applicable`, so the broader allow is all that remains
    rules = [allow(SubjectType.ROLE, "employee"), deny(SubjectType.DEPARTMENT, "Finance")]

    assert not can_view(rules, ALICE)


def test_manager_scope_accepts_own_department_whatever_its_case():
    rule = allow(SubjectType.DEPARTMENT, "Finance")

    assert rule_within_manager_scope(rule, "finance", None) is True
