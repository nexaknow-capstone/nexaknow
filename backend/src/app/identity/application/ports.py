from typing import Protocol

from app.identity.domain.users import User


# what Identity use cases need from storage, independent of any database
class UserRepository(Protocol):
    def get(self, user_id: str) -> User | None: ...

    def save(self, user: User) -> None: ...

    # changes an existing user's primary key, keeping every other field;
    # raises UserNotFound if old_id does not exist. Only the id correction
    # use case calls it (it validates new_id and checks it is free)
    def change_id(self, old_id: str, new_id: str) -> None: ...
