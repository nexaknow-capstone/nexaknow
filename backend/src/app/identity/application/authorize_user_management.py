from app.identity.domain.users import User, can_manage_user


class UserManagementDenied(Exception):
    def __init__(self, actor_id: str, target_id: str):
        super().__init__("User management not allowed")
        self.actor_id = actor_id
        self.target_id = target_id


# enforces the domain rule: callers continue only when the actor
# may manage the target; denials are later audited by this use case
def authorize_user_management(actor: User, target: User) -> None:
    if not can_manage_user(actor, target):
        raise UserManagementDenied(actor_id=actor.id, target_id=target.id)
