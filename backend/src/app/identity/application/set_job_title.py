from dataclasses import replace

from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_denial, record_success
from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.load_user_for_management import UserNotFound
from app.identity.application.ports import UserRepository
from app.identity.domain.users import Role, User, normalize_job_title

JOB_TITLE_ACTION = "user.job_title_change"


# a Super Admin sets or clears a user's business title (docs/decisions/0015).
# The actor is checked before the target is looked up, so others can never
# learn whether a user exists; only the title changes, never role or
# department. Nothing is committed here: the caller commits the change and
# its audit event together, and commits a denial on its own
def set_job_title(
    users: UserRepository,
    audit: AuditLog,
    actor_id: str,
    target_id: str,
    job_title: str | None,
) -> User:
    actor = users.get(actor_id)
    if actor is None or actor.role is not Role.SUPER_ADMIN:
        record_denial(audit, actor_id, JOB_TITLE_ACTION, target_id)
        raise UserManagementDenied(actor_id=actor_id, target_id=target_id)

    target = users.get(target_id)
    if target is None:
        raise UserNotFound(target_id)

    updated = replace(target, job_title=normalize_job_title(job_title))
    users.save(updated)
    record_success(audit, actor_id, JOB_TITLE_ACTION, target_id)
    return updated
