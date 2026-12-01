from dataclasses import dataclass

from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_denial, record_success
from app.identity.application.authorize_user_management import (
    UserManagementDenied,
    authorize_user_management,
)
from app.identity.application.ports import UserRepository
from app.identity.domain.users import Role, User, canonical_department, normalize_department

PROVISION_ACTION = "user.provision"


class UserAlreadyProvisioned(Exception):
    def __init__(self, user_id: str):
        super().__init__("User already provisioned with different details")
        self.user_id = user_id


@dataclass(frozen=True)
class ProvisionResult:
    user: User
    created: bool


# saves new_user unless it already exists. Repeating the same request is a
# no-op; existing users are never silently changed, because role and
# department changes are separate, audited operations. Provisioning sets
# no job title, so only role and department decide whether it is the same
def _save_if_new(users: UserRepository, new_user: User) -> ProvisionResult:
    existing = users.get(new_user.id)
    if existing is not None:
        if (existing.role, existing.department) != (new_user.role, new_user.department):
            raise UserAlreadyProvisioned(new_user.id)
        return ProvisionResult(user=existing, created=False)
    users.save(new_user)
    return ProvisionResult(user=new_user, created=True)


# an authorized actor gives a Clerk user their local role and department;
# the actor may only provision users they would be allowed to manage.
# Denied attempts and new users are audited through the Audit module's port;
# nothing is committed here, so the caller commits both changes together
def provision_user(
    users: UserRepository,
    audit: AuditLog,
    actor_id: str,
    new_user_id: str,
    role: Role,
    department: str,
) -> ProvisionResult:
    # stored canonical, as change_user_access does: a user stored as
    # "Finance" would never match a deny rule for "finance". Authorized on
    # the canonical form first, so a refused caller is always audited, then
    # validated (InvalidDepartment)
    new_user = User(id=new_user_id, role=role, department=canonical_department(department))
    actor = users.get(actor_id)
    try:
        if actor is None:
            raise UserManagementDenied(actor_id=actor_id, target_id=new_user_id)
        authorize_user_management(actor, new_user)
    except UserManagementDenied:
        record_denial(audit, actor_id, PROVISION_ACTION, new_user_id)
        raise
    normalize_department(department)

    result = _save_if_new(users, new_user)
    if result.created:
        record_success(audit, actor_id, PROVISION_ACTION, new_user_id)
    return result


# creates the first Super Admin, who cannot be provisioned by anyone else;
# only called from the server-side operator command, never over HTTP
def provision_initial_super_admin(
    users: UserRepository, user_id: str, department: str
) -> User:
    new_user = User(id=user_id, role=Role.SUPER_ADMIN, department=normalize_department(department))
    return _save_if_new(users, new_user).user
