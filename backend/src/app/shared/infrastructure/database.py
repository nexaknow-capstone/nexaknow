from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


# one base for every module's ORM models, so all tables share the
# metadata Alembic will use (docs/decisions/0002)
class Base(DeclarativeBase):
    pass


# no connection is opened here; the engine connects on first use
def create_database_engine(database_url: str) -> Engine:
    return create_engine(database_url)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine)
