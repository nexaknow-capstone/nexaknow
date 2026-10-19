from app.identity.application.ports import UserRepository


# another user's department, for modules that check scope against it (for
# example a Manager naming a user in a document access rule). Plain value
# only (docs/decisions/0009); None means the user is not provisioned
def get_user_department(users: UserRepository, user_id: str) -> str | None:
    user = users.get(user_id)
    return None if user is None else user.department
