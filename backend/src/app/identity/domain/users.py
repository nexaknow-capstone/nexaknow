import re
from dataclasses import dataclass
from enum import Enum

MAX_JOB_TITLE_LENGTH = 100
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")


class Role(Enum):
    SUPER_ADMIN = "super_admin"
    MANAGER = "manager"
    EMPLOYEE = "employee"


class InvalidJobTitle(ValueError):
    pass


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

    def __post_init__(self) -> None:
        if normalize_job_title(self.job_title) != self.job_title:
            raise InvalidJobTitle("Job title must be normalized")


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
