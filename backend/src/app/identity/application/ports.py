from dataclasses import dataclass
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

    # every user, ordered by role, department and id
    def list_all(self) -> list[User]: ...

    # locks every Super Admin row until the transaction ends and returns
    # how many there are, so two concurrent demotions cannot both see
    # "another Super Admin remains"
    def count_super_admins_for_update(self) -> int: ...


# a person's name and email as Clerk knows them; display only, never
# used for authorization. Either may be unknown
@dataclass(frozen=True)
class Contact:
    name: str | None
    email: str | None


# looks up names and emails for Clerk user ids (docs/decisions/0021).
# Unknown ids are simply absent; a lookup failure returns {} rather than
# blocking the user list
class ContactDirectory(Protocol):
    def contacts_for(self, user_ids: list[str]) -> dict[str, Contact]: ...
