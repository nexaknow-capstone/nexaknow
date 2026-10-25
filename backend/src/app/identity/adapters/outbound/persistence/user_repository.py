from sqlalchemy import select
from sqlalchemy.orm import Session

from app.identity.adapters.outbound.persistence.mappers import (
    record_to_user,
    user_to_record,
)
from app.identity.adapters.outbound.persistence.models import UserRecord
from app.identity.application.load_user_for_management import UserNotFound
from app.identity.domain.users import Role, User


# implements the UserRepository port with SQLAlchemy; it never commits,
# so the caller controls the transaction
class SqlAlchemyUserRepository:
    def __init__(self, session: Session):
        self._session = session

    def get(self, user_id: str) -> User | None:
        record = self._session.get(UserRecord, user_id)
        return record_to_user(record) if record else None

    # inserts a new user or updates the existing row with the same id
    def save(self, user: User) -> None:
        self._session.merge(user_to_record(user))

    # an UPDATE of the primary key on the locked row, not a merge: save()
    # with a new id would insert a second user. A new id that already
    # exists fails at the flush on the primary key
    def change_id(self, old_id: str, new_id: str) -> None:
        record = self._session.get(UserRecord, old_id, with_for_update=True)
        if record is None:
            raise UserNotFound(old_id)
        record.id = new_id
        self._session.flush()

    def list_all(self) -> list[User]:
        query = select(UserRecord).order_by(UserRecord.role, UserRecord.department, UserRecord.id)
        return [record_to_user(record) for record in self._session.scalars(query)]

    # FOR UPDATE on the matching rows, then the count of what was locked
    def count_super_admins_for_update(self) -> int:
        query = (
            select(UserRecord.id)
            .where(UserRecord.role == Role.SUPER_ADMIN.value)
            .with_for_update()
        )
        return len(self._session.scalars(query).all())
