import re

from app.audit.application.ports import ReportLookups
from app.audit.domain.events import AuditEvent, AuditOutcome

# What a report shows instead of stored values (docs/decisions/0036). These
# rules are the backend copy of the Audit screen's (frontend/src/screens/
# Audit.tsx, auditTargets.ts, documentDisplay.ts formatDepartment): a change
# to one must be made to the other. No user id, document id or stored action
# name is ever returned from here.

ACTION_LABELS = {
    "user.provision": "User provisioned",
    "user.job_title_change": "Job title changed",
    "document.upload": "Document uploaded",
    "document.approve": "Document approved",
    "document.reject": "Document rejected",
    "document.upload_blocked": "Upload blocked by malware scan",
    "document.scan_failed": "Upload not scanned",
    "audit.read": "Audit log read",
    "audit.export": "Audit report generated",
    "user.list": "User list viewed",
    "user.access_change": "Role or department changed",
    "user.disable": "Account disabled",
    "user.enable": "Account re-enabled",
    "user.disabled_access": "Disabled account refused",
    "user.id_correction_from": "User id corrected (old id)",
    "user.id_correction_to": "User id corrected (new id)",
    "document.download": "Document downloaded",
    "document.delete": "Document deleted",
    "document.restore": "Document restored",
    "document.request_deletion": "Deletion requested",
    "document.cancel_deletion_request": "Deletion request cancelled",
    "document.reject_deletion_request": "Deletion request rejected",
    "document.approve_deletion_request": "Deletion request approved",
    "document.request_purge": "Permanent deletion ordered",
    "document.purge": "Document permanently deleted",
    "document.list_deleted": "Deleted documents viewed",
    "knowledge.reindex": "Document reindexed",
    "ai.ask": "Copilot question",
    "ai.conversation_read": "Conversation opened",
    "ai.conversation_delete": "Conversation deleted",
}

OUTCOME_LABELS = {
    AuditOutcome.SUCCESS: "Success",
    AuditOutcome.DENIED: "Denied",
    AuditOutcome.FAILED: "Failed",
}

DEPARTMENT_ACRONYMS = {"it": "IT", "hr": "HR"}

# actions whose target is a document id (docs/decisions/0020, 0022)
DOCUMENT_ACTIONS = {
    "document.upload", "document.approve", "document.reject", "document.download",
    "document.delete", "document.restore", "document.request_deletion",
    "document.request_purge", "document.purge", "knowledge.reindex",
}
# a successful decision records the document; a refused one the request
DELETION_REQUEST_ACTIONS = {
    "document.approve_deletion_request", "document.reject_deletion_request",
    "document.cancel_deletion_request",
}
CONVERSATION_ACTIONS = {"ai.conversation_read", "ai.conversation_delete"}
RETIRED_USER_ID_ACTIONS = {"user.id_correction_from"}


# a known label, or an unknown action written as words, never its stored name
def action_label(action: str) -> str:
    known = ACTION_LABELS.get(action)
    if known:
        return known
    words = " ".join(word for word in re.split(r"[._]+", action) if word)
    return words[:1].upper() + words[1:]


def department_label(department: str | None) -> str:
    if not department:
        return "Not recorded"
    words = [word for word in re.split(r"[\s_-]+", department.strip()) if word]
    return " ".join(DEPARTMENT_ACRONYMS.get(w.lower(), w.lower()[:1].upper() + w.lower()[1:]) for w in words)


def actor_label(actor_id: str, lookups: ReportLookups) -> str:
    if actor_id.startswith("system:"):
        return "System"
    if actor_id not in lookups.people:
        return "Unknown user"
    return lookups.people[actor_id] or "Name not set"


def _document_label(document_id: str, lookups: ReportLookups) -> str:
    if document_id in lookups.documents:
        return lookups.documents[document_id]
    if document_id in lookups.deleted_documents:
        return f"{lookups.deleted_documents[document_id]} (deleted)"
    # permanently deleted, or never stored: its name is no longer known
    return "Document no longer available"


def target_label(event: AuditEvent, lookups: ReportLookups) -> str:
    target = event.target_id
    if target is None:
        return "—"
    if event.action in DOCUMENT_ACTIONS:
        return _document_label(target, lookups)
    if event.action in DELETION_REQUEST_ACTIONS:
        return _document_label(target, lookups) if event.outcome is AuditOutcome.SUCCESS else "A deletion request"
    if event.action in RETIRED_USER_ID_ACTIONS:
        return "A former account id"
    if event.action.startswith("user."):
        if target not in lookups.people:
            return "A user no longer listed"
        return lookups.people[target] or "A user without a name"
    # conversations are private to their owner, so no title is given
    if event.action in CONVERSATION_ACTIONS:
        return "A conversation"
    return "Not shown here"
