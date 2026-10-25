from dataclasses import dataclass

from app.audit.application.ports import AuditLog
from app.audit.application.record_event import record_denial
from app.identity.application.authorize_user_management import UserManagementDenied
from app.identity.application.ports import Contact, ContactDirectory, UserRepository
from app.identity.domain.users import Role, User

LIST_ACTION = "user.list"
UNKNOWN_CONTACT = Contact(name=None, email=None)


@dataclass(frozen=True)
class ListedUser:
    user: User
    contact: Contact


# every user, for the Super Admin's Users screen (docs/decisions/0021).
# Role, department and title come from PostgreSQL; name and email only
# from the contact directory, for display. A refusal is audited; a
# successful read records nothing. Nothing is committed here
def list_users(
    users: UserRepository, audit: AuditLog, directory: ContactDirectory, actor_id: str
) -> list[ListedUser]:
    actor = users.get(actor_id)
    if actor is None or actor.role is not Role.SUPER_ADMIN:
        record_denial(audit, actor_id, LIST_ACTION)
        raise UserManagementDenied(actor_id=actor_id, target_id="*")

    everyone = users.list_all()
    contacts = directory.contacts_for([user.id for user in everyone])
    return [ListedUser(user, contacts.get(user.id, UNKNOWN_CONTACT)) for user in everyone]
