"""Operator command: create the first Super Admin.

Usage (from backend/, with DATABASE_URL set):
    python -m app.identity.infrastructure.bootstrap_super_admin <clerk_user_id> <department>
"""
import sys

from sqlalchemy.orm import Session, sessionmaker

from app.identity.adapters.outbound.persistence.user_repository import (
    SqlAlchemyUserRepository,
)
from app.identity.application.provision_user import provision_initial_super_admin
from app.identity.domain.users import User
from app.shared.infrastructure.config import get_database_url
from app.shared.infrastructure.database import (
    create_database_engine,
    create_session_factory,
)


def bootstrap_super_admin(
    session_factory: sessionmaker[Session], clerk_user_id: str, department: str
) -> User:
    with session_factory() as session:
        user = provision_initial_super_admin(
            SqlAlchemyUserRepository(session), clerk_user_id, department
        )
        session.commit()
    return user


def main(argv: list[str]) -> int:
    if len(argv) != 2 or not all(arg.strip() for arg in argv):
        print(__doc__)
        return 2
    engine = create_database_engine(get_database_url())
    try:
        user = bootstrap_super_admin(create_session_factory(engine), *argv)
    finally:
        engine.dispose()
    print(f"Super Admin ready: {user.id} ({user.department})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
