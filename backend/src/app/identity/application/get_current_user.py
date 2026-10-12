from app.identity.application.ports import UserRepository
from app.identity.domain.users import User


class UserNotProvisioned(Exception):
    def __init__(self, user_id: str):
        super().__init__("User not provisioned")
        self.user_id = user_id


# returns the caller's own Identity record. actor_id is always the verified
# Clerk user id; reading your own profile is not a management action, so
# can_manage_user does not apply here
def get_current_user(users: UserRepository, actor_id: str) -> User:
    user = users.get(actor_id)
    if user is None:
        raise UserNotProvisioned(actor_id)
    return user
