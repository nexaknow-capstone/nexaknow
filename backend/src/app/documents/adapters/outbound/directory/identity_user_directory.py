from app.identity.application.ports import UserRepository
from app.identity.application.user_department import get_user_department


# implements Documents' UserDirectory port through Identity's application
# layer (docs/decisions/0009), so Documents never reads Identity's tables
# or domain types directly
class IdentityUserDirectory:
    def __init__(self, users: UserRepository):
        self._users = users

    def department_of(self, user_id: str) -> str | None:
        return get_user_department(self._users, user_id)
