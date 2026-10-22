from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
)
from app.documents.adapters.outbound.persistence.models import (
    DocumentAccessRuleRecord,
    DocumentRecord,
)
from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
)
from app.documents.domain.documents import (
    DocumentStatus,
    StoredFile,
    is_listed_for,
    submit_document,
)

# real PostgreSQL (nexaknow_test); migrated_engine comes from tests/conftest.py

SUPER_ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
MANAGER = Principal("user_manager", ActorRole.MANAGER, "finance")
OTHER_MANAGER = Principal("user_other_manager", ActorRole.MANAGER, "finance")
HR_MANAGER = Principal("user_hr_manager", ActorRole.MANAGER, "hr")
EMPLOYEE = Principal("user_employee", ActorRole.EMPLOYEE, "finance")
OTHER_EMPLOYEE = Principal("user_ana", ActorRole.EMPLOYEE, "finance")
HR_EMPLOYEE = Principal("user_hr_employee", ActorRole.EMPLOYEE, "hr")
PRINCIPALS = [
    SUPER_ADMIN, MANAGER, OTHER_MANAGER, HR_MANAGER, EMPLOYEE, OTHER_EMPLOYEE, HR_EMPLOYEE
]

START = datetime(2026, 10, 15, 9, 0, tzinfo=UTC)


def allow(subject_type: SubjectType, value: str) -> AccessRule:
    return AccessRule(RuleEffect.ALLOW, subject_type, value)


def deny(subject_type: SubjectType, value: str) -> AccessRule:
    return AccessRule(RuleEffect.DENY, subject_type, value)


def upload(uploader, rules, minute, department=None):
    file = StoredFile("doc.pdf", "application/pdf", 100, "f" * 64, uuid4().hex)
    return submit_document(
        uploader,
        uuid4(),
        file,
        department or uploader.department,
        tuple(rules),
        START + timedelta(minutes=minute),
    )


# each test runs inside a transaction that is rolled back afterwards
@pytest.fixture
def session(migrated_engine):
    connection = migrated_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def repository(session):
    return SqlAlchemyDocumentRepository(session)


def reload(session: Session, repository, document_id):
    # forces a real database read instead of the session's in-memory copy
    session.flush()
    session.expunge_all()
    return repository.get(document_id)


def test_saved_document_survives_a_database_round_trip(session, repository):
    rules = [allow(SubjectType.DEPARTMENT, "finance"), deny(SubjectType.USER, "user_ana"),
             allow(SubjectType.ROLE, "manager")]
    document = upload(MANAGER, rules, 1)

    repository.save(document)

    assert reload(session, repository, document.id) == document


def test_approval_with_replacement_rules_replaces_the_stored_rules(session, repository):
    pending = upload(MANAGER, [allow(SubjectType.DEPARTMENT, "finance"),
                               deny(SubjectType.USER, "user_ana")], 1)
    repository.save(pending)
    reload(session, repository, pending.id)
    approved = pending.approve(SUPER_ADMIN, START, (allow(SubjectType.USER, "user_cfo"),))

    repository.save(approved)

    assert reload(session, repository, pending.id) == approved
    stored_rules = session.scalar(
        select(func.count()).select_from(DocumentAccessRuleRecord)
        .where(DocumentAccessRuleRecord.document_id == pending.id)
    )
    assert stored_rules == 1


def test_rejection_is_stored(session, repository):
    pending = upload(MANAGER, [], 1)
    repository.save(pending)
    reload(session, repository, pending.id)

    repository.save(pending.reject(SUPER_ADMIN, START))

    stored = reload(session, repository, pending.id)
    assert stored.status is DocumentStatus.REJECTED
    assert (stored.reviewed_by, stored.reviewed_at) == ("user_admin", START)


def test_unknown_document_returns_none(repository):
    assert repository.get(uuid4()) is None


def test_unknown_document_returns_none_for_update(repository):
    assert repository.get_for_update(uuid4()) is None


# a reviewer holds the row until their transaction ends, so a second
# reviewer cannot read it as pending at the same time (docs/decisions/0017).
# Two real connections; the committed row is removed afterwards
def test_get_for_update_blocks_a_second_reviewer(migrated_engine):
    document = upload(MANAGER, [], 1)
    with Session(migrated_engine) as setup:
        SqlAlchemyDocumentRepository(setup).save(document)
        setup.commit()
    try:
        with Session(migrated_engine) as first, Session(migrated_engine) as second:
            assert SqlAlchemyDocumentRepository(first).get_for_update(document.id) == document
            second.execute(text("SET LOCAL lock_timeout = '200ms'"))
            with pytest.raises(OperationalError, match="lock"):
                SqlAlchemyDocumentRepository(second).get_for_update(document.id)
    finally:
        with Session(migrated_engine) as cleanup:
            cleanup.execute(delete(DocumentRecord).where(DocumentRecord.id == document.id))
            cleanup.commit()


def test_two_documents_cannot_share_a_storage_key(session, repository):
    first = upload(MANAGER, [], 1)
    second = upload(MANAGER, [], 2)
    clash = submit_document(MANAGER, uuid4(), first.file, "finance", (), START)
    repository.save(first)
    repository.save(second)
    session.flush()

    repository.save(clash)
    with pytest.raises(IntegrityError):
        session.flush()


# the security-critical property: SQL filtering agrees with the domain rule
# for every combination of status, rules and caller
def test_sql_listing_matches_is_listed_for_for_every_caller(session, repository):
    finance = allow(SubjectType.DEPARTMENT, "finance")
    documents = {
        "approved_finance": upload(SUPER_ADMIN, [finance], 1, "it"),
        "finance_but_employee_denied": upload(
            SUPER_ADMIN, [finance, deny(SubjectType.USER, "user_employee")], 2, "it"
        ),
        "managers_only": upload(SUPER_ADMIN, [allow(SubjectType.ROLE, "manager")], 3, "it"),
        "one_hr_user": upload(
            SUPER_ADMIN, [allow(SubjectType.USER, "user_hr_employee")], 4, "it"
        ),
        "no_rules": upload(SUPER_ADMIN, [], 5, "it"),
        "hr_but_employees_denied": upload(
            SUPER_ADMIN,
            [allow(SubjectType.DEPARTMENT, "hr"), deny(SubjectType.ROLE, "employee")],
            6,
            "it",
        ),
        "my_pending": upload(MANAGER, [finance], 7),
        "my_rejected": upload(MANAGER, [finance], 8).reject(SUPER_ADMIN, START),
        "other_manager_pending": upload(OTHER_MANAGER, [finance], 9),
        "my_approved_for_hr_only": upload(MANAGER, [finance], 10).approve(
            SUPER_ADMIN, START, (allow(SubjectType.DEPARTMENT, "hr"),)
        ),
    }
    for document in documents.values():
        repository.save(document)
    session.flush()
    session.expunge_all()

    for principal in PRINCIPALS:
        listed = {d.id for d in repository.list_for(principal)}
        expected = {d.id for d in documents.values() if is_listed_for(d, principal)}
        assert listed == expected, principal.user_id

    # a few concrete expectations, so the comparison above cannot pass vacuously
    def names(principal):
        ids = {d.id for d in repository.list_for(principal)}
        return {name for name, d in documents.items() if d.id in ids}

    assert len(names(SUPER_ADMIN)) == len(documents)
    assert names(EMPLOYEE) == {"approved_finance"}
    assert names(OTHER_EMPLOYEE) == {"approved_finance", "finance_but_employee_denied"}
    # the hr-only document is approved with "allow department hr"
    assert names(HR_EMPLOYEE) == {"one_hr_user", "my_approved_for_hr_only"}
    assert names(MANAGER) == {
        "approved_finance", "finance_but_employee_denied", "managers_only",
        "my_pending", "my_rejected",
    }
    assert names(HR_MANAGER) == {
        "managers_only", "hr_but_employees_denied", "my_approved_for_hr_only"
    }


def test_listing_is_newest_first(session, repository):
    older = upload(SUPER_ADMIN, [allow(SubjectType.DEPARTMENT, "finance")], 1, "it")
    newer = upload(SUPER_ADMIN, [allow(SubjectType.DEPARTMENT, "finance")], 2, "it")
    repository.save(older)
    repository.save(newer)
    session.flush()

    assert [d.id for d in repository.list_for(EMPLOYEE)] == [newer.id, older.id]
