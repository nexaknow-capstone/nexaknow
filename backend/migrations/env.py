from alembic import context
from sqlalchemy import create_engine

from app.shared.infrastructure.config import get_database_url
from app.shared.infrastructure.database import Base

# every module's ORM models must be imported here so their tables are
# registered in Base.metadata before Alembic reads it
import app.ai.adapters.outbound.persistence.models  # noqa: F401
import app.audit.adapters.outbound.persistence.models  # noqa: F401
import app.documents.adapters.outbound.persistence.models  # noqa: F401
import app.identity.adapters.outbound.persistence.models  # noqa: F401
import app.knowledge.adapters.outbound.persistence.models  # noqa: F401

target_metadata = Base.metadata


# offline mode writes the migration SQL as text without connecting,
# so it can be reviewed and tested without a database
def run_migrations_offline() -> None:
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(get_database_url())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
