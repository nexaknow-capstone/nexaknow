from dataclasses import replace

from sqlalchemy.orm import Session

from app.audit.adapters.outbound.directory.identity_actor_directory import IdentityActorDirectory
from app.audit.adapters.outbound.persistence.mappers import event_to_record
from app.audit.application.ports import ActorDirectory
from app.audit.domain.events import AuditEvent
from app.identity.adapters.outbound.persistence.user_repository import SqlAlchemyUserRepository


# implements the AuditLog port with SQLAlchemy; it never commits, so an
# audit event shares the transaction of the change it records. Each event
# is stored with the actor's department at that moment, read from Identity
# in the same transaction (docs/decisions/0035); every place that records
# events gets it, since all of them use this adapter
class SqlAlchemyAuditLog:
    def __init__(self, session: Session, actors: ActorDirectory | None = None):
        self._session = session
        self._actors = actors or IdentityActorDirectory(SqlAlchemyUserRepository(session))

    def record(self, event: AuditEvent) -> None:
        # reading the actor must not flush the caller's pending changes
        # earlier than they would have been
        with self._session.no_autoflush:
            department = self._actors.department_of(event.actor_id)
        self._session.add(event_to_record(replace(event, department=department or None)))
