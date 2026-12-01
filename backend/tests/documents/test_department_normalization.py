from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import literal, select, update
from sqlalchemy.orm import Session

from app.documents.adapters.inbound.api import AccessRuleInput, to_access_rule
from app.documents.adapters.outbound.persistence.document_repository import (
    SqlAlchemyDocumentRepository,
    _canonical_department,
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
    can_view,
    canonical_department,
    normalize_department,
    rule_within_manager_scope,
)
from app.documents.domain.documents import (
    StoredFile,
    UploadNotAllowed,
    check_upload_allowed,
    is_listed_for,
    submit_document,
)
from app.identity.domain.users import InvalidDepartment
from app.identity.domain.users import normalize_department as identity_normalize_department

# department ids are canonical everywhere (docs/decisions/0016): "Finance",
# " finance " and "finance" are one department. A department rule that did
# not match because of its case would let a DENY fail open, so these tests
# protect authorization, not formatting

EMPLOYEE = Principal("user_employee", ActorRole.EMPLOYEE, "finance")
HR_EMPLOYEE = Principal("user_hr", ActorRole.EMPLOYEE, "hr")
SUPER_ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
FINANCE_MANAGER = Principal("user_manager", ActorRole.MANAGER, "finance")

SPELLINGS = ["finance", "Finance", "FINANCE", " finance ", "\tFinance\n", "\r\x0bFiNaNcE\x0c "]
INVALID = [
    "", "   ", "\t\n", "fin\x00ance", "fin\nance", "fin\x7fance",
    "\u00a0finance", "finance\u2003", "f" * 256,
]


def allow(subject_type: SubjectType, value: str) -> AccessRule:
    return AccessRule(RuleEffect.ALLOW, subject_type, value)


def deny(subject_type: SubjectType, value: str) -> AccessRule:
    return AccessRule(RuleEffect.DENY, subject_type, value)


# the canonical form


@pytest.mark.parametrize("spelling", SPELLINGS)
def test_every_spelling_of_a_department_is_the_same_department(spelling):
    assert canonical_department(spelling) == "finance"
    assert normalize_department(spelling) == "finance"


@pytest.mark.parametrize("value", INVALID)
def test_values_that_would_not_compare_alike_everywhere_are_rejected(value):
    with pytest.raises(ValueError):
        normalize_department(value)


# only ASCII letters change case, so the SQL filter can repeat the rule
# exactly; other letters keep their case everywhere
def test_only_ascii_letters_are_lowercased():
    assert normalize_department("Recursos Ñandú") == "recursos Ñandú"


# Identity stores users' departments and Documents stores rules: both must
# produce the same value from the same input, or a user and a rule could
# disagree about one department
@pytest.mark.parametrize("value", [*SPELLINGS, "Human Resources", "Recursos Ñandú", *INVALID])
def test_identity_and_documents_normalize_alike(value):
    try:
        expected = normalize_department(value)
    except ValueError:
        with pytest.raises(InvalidDepartment):
            identity_normalize_department(value)
        return
    assert identity_normalize_department(value) == expected


# rules and principals


@pytest.mark.parametrize("spelling", SPELLINGS)
def test_a_department_rule_is_stored_canonical(spelling):
    assert allow(SubjectType.DEPARTMENT, spelling).subject_value == "finance"


# new rules are validated where they are written: the API's to_access_rule
# applies the department rule; role and user values are trimmed as before
@pytest.mark.parametrize("value", INVALID)
def test_an_invalid_department_rule_is_refused_when_written(value):
    with pytest.raises(ValueError):
        to_access_rule(AccessRuleInput(effect="allow", subject_type="department", subject_value=value))


def test_rules_are_cleaned_by_subject_type_when_written():
    def written(subject_type, value):
        rule = AccessRuleInput(effect="deny", subject_type=subject_type, subject_value=value)
        return to_access_rule(rule).subject_value

    assert written("department", " Finance\t") == "finance"
    assert written("user", " user_2AbC ") == "user_2AbC"
    assert written("role", " employee ") == "employee"
    with pytest.raises(ValueError):
        written("user", "   ")


# user ids are case-sensitive Clerk ids and must never be rewritten
def test_user_and_role_rules_are_not_rewritten():
    assert allow(SubjectType.USER, "user_2AbC").subject_value == "user_2AbC"
    with pytest.raises(ValueError):
        allow(SubjectType.ROLE, "Employee")


def test_a_principal_compares_with_its_canonical_department():
    assert Principal("user_x", ActorRole.EMPLOYEE, " Finance ").department == "finance"


@pytest.mark.parametrize("spelling", SPELLINGS)
def test_a_capitalised_deny_overrides_a_broader_allow(spelling):
    rules = [allow(SubjectType.ROLE, "employee"), deny(SubjectType.DEPARTMENT, spelling)]

    assert not can_view(rules, EMPLOYEE)
    assert can_view(rules, HR_EMPLOYEE)


@pytest.mark.parametrize("spelling", SPELLINGS)
def test_a_capitalised_allow_grants_its_department(spelling):
    rules = [allow(SubjectType.DEPARTMENT, spelling)]

    assert can_view(rules, EMPLOYEE)
    assert not can_view(rules, HR_EMPLOYEE)


def test_a_deny_still_overrides_an_allow_for_the_same_department():
    rules = [allow(SubjectType.DEPARTMENT, "Finance"), deny(SubjectType.DEPARTMENT, " finance")]

    assert not can_view(rules, EMPLOYEE)


# documents and Manager scope


def stored_file() -> StoredFile:
    return StoredFile("doc.pdf", "application/pdf", 100, "f" * 64, uuid4().hex)


def submit(uploader, department, rules=()):
    return submit_document(
        uploader, uuid4(), stored_file(), department, tuple(rules), datetime(2026, 11, 30, tzinfo=UTC)
    )


@pytest.mark.parametrize("spelling", SPELLINGS)
def test_owning_department_is_stored_canonical(spelling):
    assert submit(SUPER_ADMIN, spelling).owning_department == "finance"




@pytest.mark.parametrize("spelling", SPELLINGS)
def test_a_manager_uploads_into_their_own_department_however_it_is_written(spelling):
    check_upload_allowed(FINANCE_MANAGER, spelling)
    assert submit(FINANCE_MANAGER, spelling).owning_department == "finance"


@pytest.mark.parametrize("department", ["hr", "HR", " Finances "])
def test_a_manager_still_cannot_upload_into_another_department(department):
    with pytest.raises(UploadNotAllowed):
        check_upload_allowed(FINANCE_MANAGER, department)


@pytest.mark.parametrize("spelling", SPELLINGS)
def test_manager_scope_ignores_how_a_department_is_written(spelling):
    assert rule_within_manager_scope(allow(SubjectType.DEPARTMENT, spelling), "finance", None)
    assert rule_within_manager_scope(allow(SubjectType.USER, "user_ana"), "finance", spelling)
    assert not rule_within_manager_scope(allow(SubjectType.DEPARTMENT, "HR"), "finance", None)
    assert not rule_within_manager_scope(allow(SubjectType.USER, "user_ana"), "finance", " HR ")
    assert not rule_within_manager_scope(allow(SubjectType.USER, "user_ana"), "finance", None)


# the SQL listing filter, on real PostgreSQL (nexaknow_test)


@pytest.fixture
def session(migrated_engine):
    connection = migrated_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    transaction.rollback()
    connection.close()


# the SQL expression gives exactly the Python canonical form for any text,
# so the database and the domain cannot disagree about a stored value
@pytest.mark.parametrize(
    "value",
    [*SPELLINGS, *INVALID, "Recursos Ñandú", "İSTANBUL", "STRASSE ß", "\u00a0 Finance \u00a0", "a\tB"],
)
def test_sql_and_python_canonical_forms_are_identical(session, value):
    value = value.replace("\x00", "")  # PostgreSQL text cannot hold NUL
    in_sql = session.scalar(select(_canonical_department(literal(value))))

    assert in_sql == canonical_department(value)


# rules stored before this change may be written in any case: they are put
# in the database directly, bypassing the domain, and must still apply
@pytest.mark.parametrize("stored", ["Finance", " FINANCE\t", "finance"])
def test_sql_listing_applies_stored_rules_whatever_their_case(session, stored):
    repository = SqlAlchemyDocumentRepository(session)
    denied = submit(SUPER_ADMIN, "it", [allow(SubjectType.ROLE, "employee"), deny(SubjectType.DEPARTMENT, "x")])
    allowed = submit(SUPER_ADMIN, "it", [allow(SubjectType.DEPARTMENT, "x")])
    for document in (denied, allowed):
        repository.save(document)
    session.flush()
    session.execute(
        update(DocumentAccessRuleRecord)
        .where(
            DocumentAccessRuleRecord.subject_type == "department",
            DocumentAccessRuleRecord.document_id.in_([denied.id, allowed.id]),
        )
        .values(subject_value=stored)
    )
    session.expunge_all()

    finance_ids = {d.id for d in repository.list_for(EMPLOYEE)}
    hr_ids = {d.id for d in repository.list_for(HR_EMPLOYEE)}

    assert denied.id not in finance_ids
    assert allowed.id in finance_ids
    assert denied.id in hr_ids
    assert allowed.id not in hr_ids
    # the SQL filter and the domain rule agree on every stored document
    for principal, ids in ((EMPLOYEE, finance_ids), (HR_EMPLOYEE, hr_ids)):
        for document in (repository.get(denied.id), repository.get(allowed.id)):
            assert (document.id in ids) == is_listed_for(document, principal)


# a value stored before validation existed may hold a control character.
# Reading it must not fail: one such row would otherwise break every listing
# and the Copilot for everyone who can see that document. It matches no
# department, exactly as before, in SQL and in the domain alike
@pytest.mark.parametrize("stored", ["fin\x01ance", "Finance\x7f", "\t"])
def test_a_stored_invalid_department_is_read_and_matches_no_one(session, stored):
    repository = SqlAlchemyDocumentRepository(session)
    document = submit(SUPER_ADMIN, "it", [allow(SubjectType.ROLE, "employee"), deny(SubjectType.DEPARTMENT, "x")])
    repository.save(document)
    session.flush()
    session.execute(
        update(DocumentAccessRuleRecord)
        .where(
            DocumentAccessRuleRecord.subject_type == "department",
            DocumentAccessRuleRecord.document_id == document.id,
        )
        .values(subject_value=stored)
    )
    session.execute(
        update(DocumentRecord).where(DocumentRecord.id == document.id).values(owning_department=stored)
    )
    session.expunge_all()

    reloaded = repository.get(document.id)
    finance_ids = {d.id for d in repository.list_for(EMPLOYEE)}

    assert reloaded.owning_department == canonical_department(stored)
    # the deny names no real department, so the employee allow applies
    assert document.id in finance_ids
    assert is_listed_for(reloaded, EMPLOYEE)
    # a Manager is never scoped to it either
    with pytest.raises(UploadNotAllowed):
        check_upload_allowed(FINANCE_MANAGER, stored)
