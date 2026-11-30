from app.identity.application.ports import UserRepository
from app.identity.application.user_department import get_user_department


# implements Audit's ActorDirectory port through Identity's application
# layer, as Documents' IdentityUserDirectory does (docs/decisions/0009), so
# Audit never reads Identity's tables or domain types directly
class IdentityActorDirectory:
    def __init__(self, users: UserRepository):
        self._users = users

    def department_of(self, actor_id: str) -> str | None:
        return get_user_department(self._users, actor_id)
