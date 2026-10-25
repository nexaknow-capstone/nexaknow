import os
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.adapters.outbound.directory.clerk_contact_directory import (
    ClerkContactDirectory,
    NoContactDirectory,
    clerk_user_lister,
)
from app.identity.application.ports import ContactDirectory, UserRepository
from app.shared.infrastructure.request_session import get_session


# wiring: the UserRepository port is implemented by the SQLAlchemy adapter,
# built on the current request's session
def get_user_repository(
    session: Annotated[Session, Depends(get_session)],
) -> UserRepository:
    return SqlAlchemyUserRepository(session)


# names and emails come from Clerk with the same secret the backend already
# uses to verify sessions; without it, names are unknown (ids are shown)
def get_contact_directory() -> ContactDirectory:
    secret_key = os.environ.get("CLERK_SECRET_KEY")
    if not secret_key:
        return NoContactDirectory()
    return ClerkContactDirectory(clerk_user_lister(secret_key))
