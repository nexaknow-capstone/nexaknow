from dataclasses import replace
from datetime import UTC, datetime

from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_denial, record_success
from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.load_user_for_management import UserNotFound
from app.identity.application.ports import UserRepository
from app.identity.domain.users import Role, User

DISABLE_ACTION = "user.disable"
ENABLE_ACTION = "user.enable"
DISABLED_ACCESS_ACTION = "user.disabled_access"


class AccountDisabled(Exception):
    def __init__(self, user_id: str):
        super().__init__("Account disabled")
        self.user_id = user_id


class OwnStatusChange(Exception):
    def __init__(self):
        super().__init__("You cannot disable or enable your own account")


# runs before every authenticated request (docs/decisions/0023): a disabled
# account is refused and the attempt is audited, whatever its Clerk session
# says. An unprovisioned caller passes here; each endpoint already refuses
# them. Nothing is committed here
def ensure_active_account(users: UserRepository, audit: AuditLog, actor_id: str) -> None:
    user = users.get(actor_id)
    if user is not None and user.is_disabled:
        record_denial(audit, actor_id, DISABLED_ACCESS_ACTION)
        raise AccountDisabled(actor_id)


# offboarding (specification §5): a Super Admin disables or re-enables
# another user. Disabling keeps the user's record, documents and audit
# history; it takes effect on the user's next request. Refused: anyone but
# a Super Admin (audited, before the target is looked up) and changing your
# own account, which also means the last active Super Admin can never be
# disabled. An unchanged request changes and records nothing. Nothing is
# committed here
def set_account_status(
    users: UserRepository,
    audit: AuditLog,
    actor_id: str,
    target_id: str,
    active: bool,
) -> User:
    action = ENABLE_ACTION if active else DISABLE_ACTION
    actor = users.get(actor_id)
    if actor is None or actor.role is not Role.SUPER_ADMIN or actor.is_disabled:
        record_denial(audit, actor_id, action, target_id)
        raise UserManagementDenied(actor_id=actor_id, target_id=target_id)

    if target_id == actor_id:
        raise OwnStatusChange()
    target = users.get(target_id)
    if target is None:
        raise UserNotFound(target_id)
    if target.is_disabled != active:
        return target

    updated = replace(target, disabled_at=None if active else datetime.now(UTC))
    users.save(updated)
    record_success(audit, actor_id, action, target_id)
    return updated
