from dataclasses import dataclass

from app.identity.application.get_current_user import get_current_user
from app.identity.application.ports import UserRepository


# what other modules may know about the authenticated caller
# (docs/decisions/0009): plain values only, so no Identity domain type
# leaves this module. role is one of "super_admin", "manager", "employee"
@dataclass(frozen=True)
class ActorProfile:
    user_id: str
    role: str
    department: str


# raises UserNotProvisioned when the verified Clerk user has no record;
# role and department always come from PostgreSQL, never from Clerk
def get_actor_profile(users: UserRepository, actor_id: str) -> ActorProfile:
    user = get_current_user(users, actor_id)
    return ActorProfile(user_id=user.id, role=user.role.value, department=user.department)
