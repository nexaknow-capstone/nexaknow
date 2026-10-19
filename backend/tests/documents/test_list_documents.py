from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.documents.application.list_documents import list_documents
from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
)
from app.documents.domain.documents import StoredFile, submit_document

# fixture document_repository comes from tests/documents/conftest.py

SUPER_ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
MANAGER = Principal("user_manager", ActorRole.MANAGER, "finance")
OTHER_MANAGER = Principal("user_other_manager", ActorRole.MANAGER, "finance")
EMPLOYEE = Principal("user_employee", ActorRole.EMPLOYEE, "finance")

FINANCE = (AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "finance"),)
HR_ONLY = (AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "hr"),)
START = datetime(2026, 10, 15, 9, 0, tzinfo=UTC)


def upload(uploader, rules, minutes):
    file = StoredFile("doc.pdf", "application/pdf", 10, "d" * 64, uuid4().hex)
    department = "it" if uploader is SUPER_ADMIN else uploader.department
    return submit_document(
        uploader, uuid4(), file, department, rules, START + timedelta(minutes=minutes)
    )


def test_each_role_sees_only_its_documents(document_repository):
    mine_pending = upload(MANAGER, FINANCE, 1)
    mine_rejected = upload(MANAGER, FINANCE, 2).reject(SUPER_ADMIN, START)
    theirs_pending = upload(OTHER_MANAGER, FINANCE, 3)
    approved_finance = upload(SUPER_ADMIN, FINANCE, 4)
    approved_hr = upload(SUPER_ADMIN, HR_ONLY, 5)
    for document in (mine_pending, mine_rejected, theirs_pending, approved_finance, approved_hr):
        document_repository.save(document)

    def ids(principal):
        return {d.id for d in list_documents(document_repository, principal)}

    assert ids(SUPER_ADMIN) == {
        mine_pending.id, mine_rejected.id, theirs_pending.id, approved_finance.id, approved_hr.id
    }
    assert ids(MANAGER) == {mine_pending.id, mine_rejected.id, approved_finance.id}
    assert ids(OTHER_MANAGER) == {theirs_pending.id, approved_finance.id}
    assert ids(EMPLOYEE) == {approved_finance.id}


def test_documents_are_listed_newest_first(document_repository):
    older = upload(SUPER_ADMIN, FINANCE, 1)
    newer = upload(SUPER_ADMIN, FINANCE, 2)
    document_repository.save(older)
    document_repository.save(newer)

    assert [d.id for d in list_documents(document_repository, EMPLOYEE)] == [newer.id, older.id]


# even if storage filtering were wrong, the domain rule is applied again
def test_restricted_documents_are_dropped_even_if_storage_returns_them():
    restricted = upload(SUPER_ADMIN, HR_ONLY, 1)
    pending = upload(OTHER_MANAGER, FINANCE, 2)

    class LeakyRepository:
        def list_for(self, principal):
            return [restricted, pending]

    assert list_documents(LeakyRepository(), EMPLOYEE) == []
