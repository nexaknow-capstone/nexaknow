from app.identity.application.authorize_user_management import (
    UserManagementDenied,
    authorize_user_management,
)
from app.identity.application.ports import UserRepository
from app.identity.domain.users import User


class UserNotFound(Exception):
    def __init__(self, user_id: str):
        super().__init__("User not found")
        self.user_id = user_id


# loads a user that the actor wants to manage; the target is returned only
# after the backend has verified the actor may manage them
def load_user_for_management(
    users: UserRepository, actor_id: str, target_id: str
) -> User:
    # an authenticated actor with no Identity record has no rights here
    actor = users.get(actor_id)
    if actor is None:
        raise UserManagementDenied(actor_id=actor_id, target_id=target_id)

    target = users.get(target_id)
    if target is None:
        raise UserNotFound(target_id)

    authorize_user_management(actor, target)
    return target
