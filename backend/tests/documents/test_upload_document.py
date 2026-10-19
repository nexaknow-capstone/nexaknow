from hashlib import sha256

import pytest

from app.documents.application.file_validation import FileTooLarge, InvalidUpload
from app.documents.application.ports import ScanVerdict
from app.documents.application.upload_document import (
    RulesOutOfScope,
    UploadBlocked,
    UploadRequest,
    upload_document,
)
from app.documents.domain.access_policy import (
    AccessRule,
    ActorRole,
    Principal,
    RuleEffect,
    SubjectType,
)
from app.documents.domain.documents import DocumentStatus, UploadNotAllowed

# fixtures document_repository, storage, scanner_returning and directory come
# from tests/documents/conftest.py; fake_audit_log from tests/conftest.py

SUPER_ADMIN = Principal("user_admin", ActorRole.SUPER_ADMIN, "it")
MANAGER = Principal("user_manager", ActorRole.MANAGER, "finance")
EMPLOYEE = Principal("user_employee", ActorRole.EMPLOYEE, "finance")

PDF = b"%PDF-1.7 synthetic test document"
FINANCE = AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "finance")


def request(
    department: str = "finance",
    rules: tuple[AccessRule, ...] = (FINANCE,),
    filename: str = "report.pdf",
    content: bytes = PDF,
) -> UploadRequest:
    return UploadRequest(filename, content, department, rules)


@pytest.fixture
def upload(document_repository, storage, scanner_returning, directory, fake_audit_log):
    def run(uploader, upload_request, verdict=ScanVerdict.CLEAN, max_bytes=1024):
        scanner = scanner_returning(verdict)
        document = upload_document(
            document_repository, storage, scanner, directory, fake_audit_log,
            uploader, upload_request, max_bytes,
        )
        return document, scanner

    return run


def audited(audit_log) -> list[tuple]:
    return [(e.actor_id, e.action, e.outcome.value) for e in audit_log.events]


def test_manager_upload_is_stored_pending_and_audited(
    upload, document_repository, storage, fake_audit_log
):
    document, _ = upload(MANAGER, request())

    assert document.status is DocumentStatus.PENDING_APPROVAL
    assert document_repository.get(document.id) == document
    assert storage.files[document.file.storage_key] == PDF
    assert document.file.sha256 == sha256(PDF).hexdigest()
    assert document.file.content_type == "application/pdf"
    assert audited(fake_audit_log) == [("user_manager", "document.upload", "success")]


def test_super_admin_upload_is_approved_and_both_steps_are_audited(upload, fake_audit_log):
    document, _ = upload(SUPER_ADMIN, request(department="hr", rules=()))

    assert document.status is DocumentStatus.APPROVED
    assert audited(fake_audit_log) == [
        ("user_admin", "document.upload", "success"),
        ("user_admin", "document.approve", "success"),
    ]


@pytest.mark.parametrize(
    ("uploader", "department"), [(EMPLOYEE, "finance"), (MANAGER, "hr")]
)
def test_unauthorized_upload_is_denied_before_reading_the_file(
    upload, storage, fake_audit_log, uploader, department
):
    with pytest.raises(UploadNotAllowed):
        upload(uploader, request(department=department))

    assert storage.files == {}
    assert audited(fake_audit_log) == [(uploader.user_id, "document.upload", "denied")]


@pytest.mark.parametrize(
    "rule",
    [
        AccessRule(RuleEffect.ALLOW, SubjectType.DEPARTMENT, "hr"),
        AccessRule(RuleEffect.ALLOW, SubjectType.USER, "user_hr"),
        AccessRule(RuleEffect.ALLOW, SubjectType.USER, "user_unknown"),
        AccessRule(RuleEffect.ALLOW, SubjectType.ROLE, "employee"),
    ],
)
def test_manager_rules_outside_their_scope_are_denied(upload, storage, fake_audit_log, rule):
    with pytest.raises(RulesOutOfScope):
        upload(MANAGER, request(rules=(rule,)))

    assert storage.files == {}
    assert audited(fake_audit_log) == [("user_manager", "document.upload", "denied")]


def test_manager_may_name_users_in_their_own_department(upload):
    rule = AccessRule(RuleEffect.ALLOW, SubjectType.USER, "user_ana")

    document, _ = upload(MANAGER, request(rules=(rule,)))

    assert document.access_rules == (rule,)


def test_super_admin_rules_are_not_limited_to_a_department(upload):
    rules = (AccessRule(RuleEffect.ALLOW, SubjectType.ROLE, "employee"),)

    document, _ = upload(SUPER_ADMIN, request(department="it", rules=rules))

    assert document.access_rules == rules


@pytest.mark.parametrize(
    ("verdict", "action"),
    [(ScanVerdict.INFECTED, "document.upload_blocked"), (ScanVerdict.ERROR, "document.scan_failed")],
)
def test_infected_or_unscanned_files_are_never_stored(
    upload, storage, document_repository, fake_audit_log, verdict, action
):
    with pytest.raises(UploadBlocked) as blocked:
        upload(MANAGER, request(), verdict=verdict)

    assert blocked.value.verdict is verdict
    assert storage.files == {}
    assert document_repository.documents == {}
    assert audited(fake_audit_log) == [("user_manager", action, "denied")]


def test_scanner_that_raises_is_treated_as_an_error(
    document_repository, storage, directory, fake_audit_log
):
    class BrokenScanner:
        def scan(self, content: bytes) -> ScanVerdict:
            raise ConnectionError("scanner unreachable")

    with pytest.raises(UploadBlocked) as blocked:
        upload_document(
            document_repository, storage, BrokenScanner(), directory, fake_audit_log,
            MANAGER, request(), 1024,
        )

    assert blocked.value.verdict is ScanVerdict.ERROR
    assert storage.files == {}


@pytest.mark.parametrize(
    ("upload_request", "error"),
    [
        (request(filename="tool.exe", content=b"MZ"), InvalidUpload),
        (request(filename="fake.pdf", content=b"not a pdf"), InvalidUpload),
        (request(content=b"%PDF-" + b"x" * 2000), FileTooLarge),
    ],
)
def test_invalid_files_are_rejected_and_never_stored(upload, storage, upload_request, error):
    with pytest.raises(error):
        upload(MANAGER, upload_request)

    assert storage.files == {}


def test_failure_after_storing_removes_the_stored_file(
    storage, scanner_returning, directory, fake_audit_log
):
    class FailingRepository:
        def save(self, document) -> None:
            raise RuntimeError("database unavailable")

        def get(self, document_id):
            return None

    with pytest.raises(RuntimeError):
        upload_document(
            FailingRepository(), storage, scanner_returning(), directory, fake_audit_log,
            MANAGER, request(), 1024,
        )

    assert storage.files == {}
    assert len(storage.deleted) == 1
