from dataclasses import replace

from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_denial, record_success
from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.load_user_for_management import UserNotFound
from app.identity.application.ports import UserRepository
from app.identity.domain.users import Role, User, check_clerk_user_id

# the audit trail holds one target per event, so a correction is recorded
# as two events in the same transaction: the old id, then the new one.
# Earlier events keep the ids they were recorded with
ID_CORRECTION_FROM = "user.id_correction_from"
ID_CORRECTION_TO = "user.id_correction_to"


class UserIdCorrectionRefused(Exception):
    pass


class UnexpectedUser(UserIdCorrectionRefused):
    def __init__(self):
        super().__init__("The user's role or department is not the expected one")


class UserIdTaken(UserIdCorrectionRefused):
    def __init__(self):
        super().__init__("The new id already belongs to a user")


class SameUserId(UserIdCorrectionRefused):
    def __init__(self):
        super().__init__("The new id is the same as the old id")


# replaces a stored user id that cannot match any Clerk session (spaces, a
# placeholder) with the real Clerk user id. Operator-only (the
# correct_user_id command); the actor must be a Super Admin, and the old
# row is identified by its exact id plus the role and department the
# operator expects, never by role or department alone. Only the id
# changes. Nothing is committed here: the caller commits the change and
# both audit events together, and a denial on its own
def correct_user_id(
    users: UserRepository,
    audit: AuditLog,
    actor_id: str,
    old_id: str,
    new_id: str,
    expected_role: Role,
    expected_department: str,
) -> User:
    actor = users.get(actor_id)
    if actor is None or actor.role is not Role.SUPER_ADMIN:
        record_denial(audit, actor_id, ID_CORRECTION_FROM, old_id)
        raise UserManagementDenied(actor_id=actor_id, target_id=old_id)

    check_clerk_user_id(new_id)
    if new_id == old_id:
        raise SameUserId()

    user = users.get(old_id)
    if user is None:
        raise UserNotFound(old_id)
    if (user.role, user.department) != (expected_role, expected_department):
        raise UnexpectedUser()
    if users.get(new_id) is not None:
        raise UserIdTaken()

    users.change_id(old_id, new_id)
    record_success(audit, actor_id, ID_CORRECTION_FROM, old_id)
    record_success(audit, actor_id, ID_CORRECTION_TO, new_id)
    return replace(user, id=new_id)
