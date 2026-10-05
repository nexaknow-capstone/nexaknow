from sqlalchemy.orm import Session

from app.identity.adapters.outbound.persistence.mappers import (
    record_to_user,
    user_to_record,
)
from app.identity.adapters.outbound.persistence.models import UserRecord
from app.identity.domain.users import User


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
