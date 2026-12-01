from app.audit.application.ports import AuditLog, ReportLookups
from app.documents.application.list_documents import list_documents
from app.documents.application.manage_deletion import list_deleted_documents
from app.documents.application.ports import DocumentRepository
from app.documents.domain.access_policy import ActorRole, Principal
from app.identity.application.list_users import list_users
from app.identity.application.ports import ContactDirectory, UserRepository


# implements Audit's ReportNames port through the application functions the
# Users and Documents screens already use (docs/decisions/0009, 0036), so a
# report names exactly what its Super Admin could look up there: each list
# is read once per report, never per event. Both functions check the
# Super Admin role again themselves
class ApplicationReportNames:
    def __init__(
        self,
        users: UserRepository,
        directory: ContactDirectory,
        documents: DocumentRepository,
        audit: AuditLog,
    ):
        self._users = users
        self._directory = directory
        self._documents = documents
        self._audit = audit

    def lookups(self, actor_id: str) -> ReportLookups:
        listed = list_users(self._users, self._audit, self._directory, actor_id)
        actor = next((entry.user for entry in listed if entry.user.id == actor_id), None)
        principal = Principal(actor_id, ActorRole.SUPER_ADMIN, actor.department if actor else "")
        return ReportLookups(
            people={entry.user.id: entry.contact.name for entry in listed},
            documents={str(d.id): d.file.filename for d in list_documents(self._documents, principal)},
            deleted_documents={
                str(d.id): d.file.filename
                for d in list_deleted_documents(self._documents, self._audit, principal)
            },
        )
