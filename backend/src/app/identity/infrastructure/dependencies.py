from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.application.ports import UserRepository
from app.shared.infrastructure.request_session import get_session


# wiring: the UserRepository port is implemented by the SQLAlchemy adapter,
# built on the current request's session
def get_user_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserRepository:
    return SqlAlchemyUserRepository(session)
