from typing import Protocol

from app.identity.domain.users import User


# what Identity use cases need from storage, independent of any database
class UserRepository(Protocol):
    def get(self, user_id: str) -> User | None: ...

    def save(self, user: User) -> None: ...
