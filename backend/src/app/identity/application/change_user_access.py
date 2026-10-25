from dataclasses import replace

from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_denial, record_success
from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.load_user_for_management import UserNotFound
from app.identity.application.ports import UserRepository
from app.identity.domain.users import Role, User, normalize_department

ACCESS_ACTION = "user.access_change"


class AccessChangeRefused(Exception):
    pass


class OwnAccessChange(AccessChangeRefused):
    def __init__(self):
        super().__init__("You cannot change your own role or department")


class LastSuperAdmin(AccessChangeRefused):
    def __init__(self):
        super().__init__("The last Super Admin cannot be demoted")


# a Super Admin changes another user's role and department
# (specification §4: Super Admin manages users, roles and departments;
# Managers cannot promote or alter another department; docs/decisions/0021).
# Refused: anyone but a Super Admin (audited, before the target is looked
# up), changing your own access, and demoting the last Super Admin (all
# Super Admin rows are locked first, so concurrent demotions cannot both
# pass). An unchanged request changes and records nothing. The new role
# applies from the user's next request, since every request reads it from
# PostgreSQL. Nothing is committed here
def change_user_access(
    users: UserRepository,
    audit: AuditLog,
    actor_id: str,
    target_id: str,
    role: Role,
    department: str,
) -> User:
    actor = users.get(actor_id)
    if actor is None or actor.role is not Role.SUPER_ADMIN:
        record_denial(audit, actor_id, ACCESS_ACTION, target_id)
        raise UserManagementDenied(actor_id=actor_id, target_id=target_id)

    department = normalize_department(department)
    if target_id == actor_id:
        raise OwnAccessChange()
    target = users.get(target_id)
    if target is None:
        raise UserNotFound(target_id)
    if (target.role, target.department) == (role, department):
        return target

    if target.role is Role.SUPER_ADMIN and role is not Role.SUPER_ADMIN:
        if users.count_super_admins_for_update() <= 1:
            raise LastSuperAdmin()

    updated = replace(target, role=role, department=department)
    users.save(updated)
    record_success(audit, actor_id, ACCESS_ACTION, target_id)
    return updated
