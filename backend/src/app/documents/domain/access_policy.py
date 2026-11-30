import re
import string
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum

# a department id is lowercase and trimmed (docs/decisions/0016), so
# "Finance", " finance " and "finance" are one department everywhere. The
# canonical form uses only ASCII whitespace and ASCII letters, so the SQL
# filter can apply exactly the same steps (document_repository.py) and
# Identity applies the same rule (identity/domain/users.py)
DEPARTMENT_WHITESPACE = " \t\n\r\x0b\x0c"
MAX_DEPARTMENT_LENGTH = 255
_ASCII_LOWERCASE = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")


# the canonical form of a department, used for every comparison; it never
# rejects anything, so values already stored still compare correctly
def canonical_department(raw: str) -> str:
    return raw.strip(DEPARTMENT_WHITESPACE).translate(_ASCII_LOWERCASE)


# the canonical form of a department being written (the upload and review
# API); a value that would not compare the same way everywhere is rejected
# (ValueError). The same rule as Identity's (docs/decisions/0034)
def normalize_department(raw: str) -> str:
    department = canonical_department(raw)
    if not department or len(department) > MAX_DEPARTMENT_LENGTH:
        raise ValueError("Department must be 1 to 255 characters")
    if _CONTROL_CHARACTERS.search(department) or department[0].isspace() or department[-1].isspace():
        raise ValueError("Department contains invalid characters")
    return department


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

    def __post_init__(self) -> None:
        object.__setattr__(self, "department", canonical_department(self.department))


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
        if not self.subject_value:
            raise ValueError("Access rules need a subject")
        # a department rule written "Finance" must match the department
        # "finance": otherwise a deny would never apply and fail open. Only
        # the canonical form here, never a rejection: rules are also rebuilt
        # from stored rows, and one old row must not break every read. New
        # values are validated where they are written (normalize_department)
        if self.subject_type is SubjectType.DEPARTMENT:
            object.__setattr__(self, "subject_value", canonical_department(self.subject_value))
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
    manager_department = canonical_department(manager_department)
    if rule.subject_type is SubjectType.DEPARTMENT:
        return rule.subject_value == manager_department
    if rule.subject_type is SubjectType.USER:
        return subject_department is not None and canonical_department(subject_department) == manager_department
    return False


# deny by default: visible only if an allow rule applies and no deny rule
# applies, so an explicit deny always overrides broader access
def can_view(rules: Iterable[AccessRule], principal: Principal) -> bool:
    applicable = [rule for rule in rules if rule.applies_to(principal)]
    if any(rule.effect is RuleEffect.DENY for rule in applicable):
        return False
    return any(rule.effect is RuleEffect.ALLOW for rule in applicable)
