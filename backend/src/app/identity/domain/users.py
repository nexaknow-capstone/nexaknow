from dataclasses import dataclass
from enum import Enum


class Role(Enum):
    SUPER_ADMIN = "super_admin"
    MANAGER = "manager"
    EMPLOYEE = "employee"


@dataclass(frozen=True)
class User:
    id: str
    role: Role
    department: str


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
