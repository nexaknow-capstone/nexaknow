from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum


# the roles Documents needs to know about; values match the role names in
# Identity's application contract
class ActorRole(Enum):
    SUPER_ADMIN = "super_admin"
    MANAGER = "manager"
    EMPLOYEE = "employee"


# Documents' own view of the authenticated caller (docs/decisions/0009);
# built from Identity's application contract, never from Identity's domain
@dataclass(frozen=True)
class Principal:
    user_id: str
    role: ActorRole
    department: str


class RuleEffect(Enum):
    ALLOW = "allow"
    DENY = "deny"


class SubjectType(Enum):
    ROLE = "role"
    DEPARTMENT = "department"
    USER = "user"


@dataclass(frozen=True)
class AccessRule:
    effect: RuleEffect
    subject_type: SubjectType
    subject_value: str

    def __post_init__(self) -> None:
        # Identity stores departments lowercase and trimmed
        # (identity/domain/users.py), so rules must agree: a rule written
        # "Finance" never matches the department "finance", and a DENY that
        # never matches fails open
        if self.subject_type is SubjectType.DEPARTMENT:
            object.__setattr__(
                self, "subject_value", self.subject_value.strip().lower()
            )
        if not self.subject_value:
            raise ValueError("Access rules need a subject")
        if self.subject_type is SubjectType.ROLE:
            ActorRole(self.subject_value)  # raises for an unknown role

    def applies_to(self, principal: Principal) -> bool:
        if self.subject_type is SubjectType.ROLE:
            return principal.role.value == self.subject_value
        if self.subject_type is SubjectType.DEPARTMENT:
            return principal.department == self.subject_value
        return principal.user_id == self.subject_value


# Managers may propose rules only for their own department and users within
# it (docs/decisions/0009); role rules span departments, so they are out of
# scope. subject_department is the department of the user a USER rule names
def rule_within_manager_scope(
    rule: AccessRule, manager_department: str, subject_department: str | None
) -> bool:
    if rule.subject_type is SubjectType.DEPARTMENT:
        return rule.subject_value == manager_department
    if rule.subject_type is SubjectType.USER:
        return subject_department == manager_department
    return False


# deny by default: visible only if an allow rule applies and no deny rule
# applies, so an explicit deny always overrides broader access
def can_view(rules: Iterable[AccessRule], principal: Principal) -> bool:
    applicable = [rule for rule in rules if rule.applies_to(principal)]
    if any(rule.effect is RuleEffect.DENY for rule in applicable):
        return False
    return any(rule.effect is RuleEffect.ALLOW for rule in applicable)
