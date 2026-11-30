import re
import string
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

MAX_JOB_TITLE_LENGTH = 100
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")

# a Clerk user id such as user_2abc…, matched exactly and never trimmed:
# users.id must equal the verified session's user id, so " user_…" or a
# placeholder would be stored under an id no one can sign in with. The API
# uses the same pattern string
CLERK_USER_ID_PATTERN = r"^user_[A-Za-z0-9]+$"
MAX_USER_ID_LENGTH = 255
_CLERK_USER_ID = re.compile(r"user_[A-Za-z0-9]+")


class Role(Enum):
    SUPER_ADMIN = "super_admin"
    MANAGER = "manager"
    EMPLOYEE = "employee"


class InvalidJobTitle(ValueError):
    pass


class InvalidUserId(ValueError):
    pass


class InvalidDepartment(ValueError):
    pass


MAX_DEPARTMENT_LENGTH = 255


# department ids are lowercase and trimmed (docs/decisions/0016), so
# "Finance " and "finance" are the same department in every access rule.
# The same rule as Documents' normalize_department
# (documents/domain/access_policy.py), whose SQL filter repeats it step for
# step: trim ASCII whitespace, lowercase only A-Z, and refuse anything that
# would not compare the same way everywhere
DEPARTMENT_WHITESPACE = " \t\n\r\x0b\x0c"
_ASCII_LOWERCASE = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)


# the canonical form only, never rejecting anything: for comparisons, such
# as authorizing a request before its values are validated
def canonical_department(raw: str) -> str:
    return raw.strip(DEPARTMENT_WHITESPACE).translate(_ASCII_LOWERCASE)


def normalize_department(raw: str) -> str:
    department = canonical_department(raw)
    if not department:
        raise InvalidDepartment("Department cannot be blank")
    if len(department) > MAX_DEPARTMENT_LENGTH:
        raise InvalidDepartment("Department is too long")
    if CONTROL_CHARACTERS.search(department) or department[0].isspace() or department[-1].isspace():
        raise InvalidDepartment("Department contains invalid characters")
    return department


# checked where ids enter the system (provisioning, id correction); User
# itself does not enforce it, so rows stored before this rule can still be
# loaded and corrected
def check_clerk_user_id(user_id: str) -> str:
    if len(user_id) > MAX_USER_ID_LENGTH or not _CLERK_USER_ID.fullmatch(user_id):
        raise InvalidUserId("Not a Clerk user id")
    return user_id


# a business title such as "CEO" (docs/decisions/0015): descriptive profile
# data only. Authorization uses role and department, never the title
def normalize_job_title(raw: str | None) -> str | None:
    if raw is None:
        return None
    title = raw.strip()
    if not title:
        raise InvalidJobTitle("Job title cannot be blank")
    if len(title) > MAX_JOB_TITLE_LENGTH:
        raise InvalidJobTitle("Job title is too long")
    if CONTROL_CHARACTERS.search(title):
        raise InvalidJobTitle("Job title contains invalid characters")
    return title


@dataclass(frozen=True)
class User:
    id: str
    role: Role
    department: str
    job_title: str | None = None
    # set while the account is disabled (offboarding, docs/decisions/0023);
    # a disabled user is refused on every request but keeps their record
    # and audit history
    disabled_at: datetime | None = None

    def __post_init__(self) -> None:
        if normalize_job_title(self.job_title) != self.job_title:
            raise InvalidJobTitle("Job title must be normalized")

    @property
    def is_disabled(self) -> bool:
        return self.disabled_at is not None


# Super Admin manages any user; a Manager manages only Employees in their
# own department; Employees have no user administration.
def can_manage_user(actor: User, target: User) -> bool:
    if actor.role is Role.SUPER_ADMIN:
        return True
    if actor.role is Role.MANAGER:
        return (
            target.role is Role.EMPLOYEE
            and target.department == actor.department
        )
    return False
