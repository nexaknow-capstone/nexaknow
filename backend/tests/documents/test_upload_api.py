import json
import os

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.adapters.outbound.persistence.models import AuditEventRecord
from app.documents.adapters.inbound.api import get_upload_services_builder
from app.documents.adapters.outbound.persistence.models import DocumentRecord
from app.documents.adapters.outbound.scanning.clamav_scanner import ClamAvScanner
from app.documents.adapters.outbound.storage.local_storage import LocalDocumentStorage
from app.documents.application.ports import ScanVerdict
from app.documents.infrastructure.config import get_clamav_settings
from app.documents.infrastructure.dependencies import UploadServices
from app.main import app
from app.shared.infrastructure.request_session import get_session

# fixtures client and sign_in_as come from tests/conftest.py: the real app
# on the test PostgreSQL with only Clerk verification replaced. Seeded
# users: user_admin (Super Admin, it), user_manager (Manager, finance),
# user_employee (Employee, finance), user_other (Employee, hr).
# Storage is a real LocalDocumentStorage in a temporary folder; only the
# malware scanner is a test double (docs/decisions/0011)

LIMIT = 1024
PDF = b"%PDF-1.7 synthetic NexaKnow test document"
FINANCE = {"effect": "allow", "subject_type": "department", "subject_value": "finance"}
RESPONSE_FIELDS = {
    "id", "filename", "content_type", "size_bytes", "owning_department",
    "uploaded_by", "uploaded_at", "status", "reviewed_by", "reviewed_at", "deletion_request",
}


class Scanner:
    def __init__(self, verdict=ScanVerdict.CLEAN, error=None):
        self.verdict = verdict
        self.error = error
        self.scanned = 0

    def scan(self, content):
        self.scanned += 1
        if self.error:
            raise self.error
        return self.verdict


class BrokenStorage:
    def put(self, content):
        raise OSError("disk full")

    def delete(self, storage_key):
        raise AssertionError("nothing was stored")


@pytest.fixture
def storage_dir(tmp_path):
    return tmp_path / "documents"


# swaps the configured scanner and storage for this test's; returns a
# function so a test can choose a different scanner or storage
@pytest.fixture
def services(client, storage_dir):
    def use(scanner=None, storage=None):
        chosen = UploadServices(
            storage=storage or LocalDocumentStorage(storage_dir),
            scanner=scanner or Scanner(),
            max_bytes=LIMIT,
        )
        app.dependency_overrides[get_upload_services_builder] = lambda: lambda: chosen
        return chosen

    use()
    return use


def upload(client, *, filename="report.pdf", content=PDF, department="finance",
           rules=(FINANCE,), data=None):
    form = {"owning_department": department, "access_rules": json.dumps(list(rules))}
    form.update(data or {})
    return client.post(
        "/documents", files={"file": (filename, content, "application/pdf")}, data=form
    )


def stored_files(storage_dir):
    return [] if not storage_dir.exists() else [p for p in storage_dir.iterdir()]


def document_count(engine):
    with Session(engine) as session:
        return len(session.scalars(select(DocumentRecord)).all())


def audit_trail(engine):
    with Session(engine) as session:
        records = session.scalars(select(AuditEventRecord)).all()
        return sorted((r.actor_id, r.action, r.outcome) for r in records)


def listed_ids(client, sign_in_as, user_id):
    sign_in_as(user_id)
    return {document["id"] for document in client.get("/documents").json()}


# the form is read after authorization, so its contract is documented by
# hand; this keeps that documentation accurate


def test_openapi_documents_the_upload_form_and_errors():
    operation = app.openapi()["paths"]["/documents"]["post"]

    schema = operation["requestBody"]["content"]["multipart/form-data"]["schema"]
    assert operation["requestBody"]["required"] is True
    assert schema["required"] == ["file", "owning_department", "access_rules"]
    assert schema["properties"]["file"]["contentMediaType"] == "application/octet-stream"
    assert {"201", "403", "413", "422", "503"} <= set(operation["responses"])
    assert operation["security"] == [{"HTTPBearer": []}]


# authentication and provisioning


def test_upload_without_clerk_token_is_rejected(client, services, monkeypatch):
    monkeypatch.setenv("CLERK_SECRET_KEY", "sk_test_fake")
    monkeypatch.setenv("CLERK_AUTHORIZED_PARTIES", "http://localhost:5173")

    assert upload(client).status_code == 401


def test_unprovisioned_user_cannot_upload(client, sign_in_as, services, storage_dir, migrated_engine):
    sign_in_as("user_not_in_database")

    response = upload(client)

    assert response.status_code == 403
    assert response.json() == {"detail": "Access denied"}
    assert response.headers["Cache-Control"] == "no-store"
    assert stored_files(storage_dir) == []
    assert document_count(migrated_engine) == 0


# who may upload, and what they get


def test_manager_upload_is_pending_and_audited(client, sign_in_as, services, storage_dir, migrated_engine):
    sign_in_as("user_manager")

    response = upload(client)

    assert response.status_code == 201
    assert response.headers["Cache-Control"] == "no-store"
    body = response.json()
    assert set(body) == RESPONSE_FIELDS
    assert body["status"] == "pending_approval"
    assert body["uploaded_by"] == "user_manager"
    assert body["owning_department"] == "finance"
    assert body["filename"] == "report.pdf"
    assert body["content_type"] == "application/pdf"
    assert body["size_bytes"] == len(PDF)
    assert body["reviewed_by"] is None and body["reviewed_at"] is None
    assert len(stored_files(storage_dir)) == 1
    assert audit_trail(migrated_engine) == [("user_manager", "document.upload", "success")]


def test_super_admin_upload_is_approved_and_both_steps_are_audited(
    client, sign_in_as, services, migrated_engine
):
    sign_in_as("user_admin")

    body = upload(client, department="hr", rules=[]).json()

    assert body["status"] == "approved"
    assert body["reviewed_by"] == "user_admin"
    assert body["owning_department"] == "hr"
    assert audit_trail(migrated_engine) == [
        ("user_admin", "document.approve", "success"),
        ("user_admin", "document.upload", "success"),
    ]


def test_employee_cannot_upload_and_the_denial_is_audited(
    client, sign_in_as, services, storage_dir, migrated_engine
):
    sign_in_as("user_employee")

    response = upload(client)

    assert response.status_code == 403
    assert response.json() == {"detail": "Upload not allowed"}
    assert response.headers["Cache-Control"] == "no-store"
    assert stored_files(storage_dir) == []
    assert document_count(migrated_engine) == 0
    assert audit_trail(migrated_engine) == [("user_employee", "document.upload", "denied")]


# a job title is display data (docs/decisions/0015): an Employee titled
# "CEO" is still an Employee, refused and audited like any other
def test_a_job_title_grants_no_upload_rights(
    client, sign_in_as, services, storage_dir, migrated_engine
):
    sign_in_as("user_admin")
    assert client.put(
        "/identity/users/user_employee/job-title", json={"job_title": "CEO"}
    ).status_code == 200
    sign_in_as("user_employee")

    response = upload(client)

    assert response.status_code == 403
    assert response.json() == {"detail": "Upload not allowed"}
    assert stored_files(storage_dir) == []
    assert document_count(migrated_engine) == 0
    assert audit_trail(migrated_engine) == [
        ("user_admin", "user.job_title_change", "success"),
        ("user_employee", "document.upload", "denied"),
    ]


def test_manager_cannot_upload_into_another_department(client, sign_in_as, services, migrated_engine):
    sign_in_as("user_manager")

    response = upload(client, department="hr", rules=[])

    assert response.status_code == 403
    assert document_count(migrated_engine) == 0
    assert audit_trail(migrated_engine) == [("user_manager", "document.upload", "denied")]


@pytest.mark.parametrize(
    "rule",
    [
        {"effect": "allow", "subject_type": "department", "subject_value": "hr"},
        {"effect": "allow", "subject_type": "role", "subject_value": "employee"},
        {"effect": "allow", "subject_type": "user", "subject_value": "user_other"},
        {"effect": "allow", "subject_type": "user", "subject_value": "user_unknown"},
    ],
    ids=["other-department", "role-rule", "user-in-other-department", "unknown-user"],
)
def test_manager_rules_outside_their_scope_are_denied_alike(
    client, sign_in_as, services, storage_dir, migrated_engine, rule
):
    sign_in_as("user_manager")

    response = upload(client, rules=[rule])

    # the same answer whether the user exists or not
    assert response.status_code == 403
    assert response.json() == {"detail": "Upload not allowed"}
    assert stored_files(storage_dir) == []
    assert audit_trail(migrated_engine) == [("user_manager", "document.upload", "denied")]


def test_manager_may_name_a_user_in_their_own_department(client, sign_in_as, services):
    sign_in_as("user_manager")
    deny_employee = {"effect": "deny", "subject_type": "user", "subject_value": "user_employee"}

    assert upload(client, rules=[FINANCE, deny_employee]).status_code == 201


# the caller cannot assert identity or authorization facts


def test_client_supplied_identity_and_status_fields_are_ignored(client, sign_in_as, services):
    sign_in_as("user_manager")

    body = upload(
        client,
        data={
            "uploaded_by": "user_admin",
            "role": "super_admin",
            "department": "hr",
            "status": "approved",
            "reviewed_by": "user_admin",
        },
    ).json()

    assert body["uploaded_by"] == "user_manager"
    assert body["status"] == "pending_approval"
    assert body["reviewed_by"] is None


# visibility after upload: explicit rules only, deny by default


def test_uploaded_document_follows_its_rules_with_explicit_deny(client, sign_in_as, services):
    sign_in_as("user_admin")
    deny_employee = {"effect": "deny", "subject_type": "user", "subject_value": "user_employee"}
    hr = {"effect": "allow", "subject_type": "department", "subject_value": "hr"}
    document_id = upload(client, rules=[FINANCE, hr, deny_employee]).json()["id"]

    assert document_id in listed_ids(client, sign_in_as, "user_manager")
    assert document_id in listed_ids(client, sign_in_as, "user_other")
    assert document_id not in listed_ids(client, sign_in_as, "user_employee")


# department values are canonical (docs/decisions/0016): a DENY written
# "Finance" must still hide the document from the finance department, or it
# would fail open
def test_a_capitalised_department_deny_is_enforced_end_to_end(client, sign_in_as, services):
    sign_in_as("user_admin")
    employees = {"effect": "allow", "subject_type": "role", "subject_value": "employee"}
    no_finance = {"effect": "deny", "subject_type": "department", "subject_value": " Finance "}
    document_id = upload(client, department="IT", rules=[employees, no_finance]).json()["id"]

    assert document_id not in listed_ids(client, sign_in_as, "user_employee")
    assert document_id in listed_ids(client, sign_in_as, "user_other")


# the one department rule (docs/decisions/0034), as for users' departments
@pytest.mark.parametrize("department", ["  Finance ", "\tFINANCE\n"])
def test_owning_department_is_stored_canonical(client, sign_in_as, services, department):
    sign_in_as("user_admin")

    response = upload(client, department=department)

    assert response.status_code == 201
    assert response.json()["owning_department"] == "finance"


# Documents and Identity follow one validation policy for departments
# (docs/decisions/0034): the same input is accepted by both, with the same
# stored value, or refused by both
@pytest.mark.parametrize(
    "department",
    [" Finance ", "\tHR\n", "Recursos Ñandú", "\u00a0finance", "finance\u2003", "fin\x01ance", "  "],
)
def test_documents_and_identity_accept_the_same_departments(client, sign_in_as, services, department):
    sign_in_as("user_admin")

    uploaded = upload(client, department=department, rules=[])
    provisioned = client.post(
        "/identity/users", json={"user_id": "user_new", "role": "employee", "department": department},
    )

    assert (uploaded.status_code, provisioned.status_code) in {(201, 201), (422, 422)}
    if uploaded.status_code == 201:
        assert uploaded.json()["owning_department"] == provisioned.json()["department"]


def test_a_manager_may_write_their_own_department_in_any_case(client, sign_in_as, services):
    sign_in_as("user_manager")

    response = upload(client, department="FINANCE", rules=[
        {"effect": "allow", "subject_type": "department", "subject_value": "Finance"},
    ])

    assert response.status_code == 201
    assert response.json()["owning_department"] == "finance"


@pytest.mark.parametrize(
    ("department", "rules", "detail"),
    [
        ("fin\x01ance", [FINANCE], "Invalid owning department"),
        ("\u00a0finance", [FINANCE], "Invalid owning department"),
        ("   ", [FINANCE], "Invalid owning department"),
        ("finance", [{"effect": "allow", "subject_type": "department", "subject_value": "fin\tance"}],
         "Invalid access rules"),
        ("finance", [{"effect": "allow", "subject_type": "department", "subject_value": "finance\u2003"}],
         "Invalid access rules"),
    ],
    ids=["control-character", "edge-non-ascii-space", "only-spaces", "rule-with-control-character",
         "rule-with-edge-non-ascii-space"],
)
def test_departments_that_would_not_compare_alike_are_refused(
    client, sign_in_as, services, storage_dir, migrated_engine, department, rules, detail
):
    sign_in_as("user_admin")

    response = upload(client, department=department, rules=rules)

    assert response.status_code == 422
    assert response.json() == {"detail": detail}
    assert stored_files(storage_dir) == []
    assert document_count(migrated_engine) == 0


def test_empty_rules_do_not_grant_the_owning_department_access(client, sign_in_as, services):
    sign_in_as("user_admin")
    document_id = upload(client, department="finance", rules=[]).json()["id"]

    assert document_id in listed_ids(client, sign_in_as, "user_admin")
    assert document_id not in listed_ids(client, sign_in_as, "user_employee")
    assert document_id not in listed_ids(client, sign_in_as, "user_manager")


def test_pending_upload_is_listed_only_for_its_manager_and_super_admin(client, sign_in_as, services):
    sign_in_as("user_manager")
    document_id = upload(client).json()["id"]

    assert document_id in listed_ids(client, sign_in_as, "user_manager")
    assert document_id in listed_ids(client, sign_in_as, "user_admin")
    assert document_id not in listed_ids(client, sign_in_as, "user_employee")


# access rule format


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        "{}",
        '[{"effect": "maybe", "subject_type": "department", "subject_value": "finance"}]',
        '[{"effect": "allow", "subject_type": "group", "subject_value": "finance"}]',
        '[{"effect": "allow", "subject_type": "role", "subject_value": "auditor"}]',
        '[{"effect": "allow", "subject_type": "department", "subject_value": ""}]',
        '[{"effect": "allow", "subject_type": "department"}]',
        json.dumps([FINANCE] * 51),
    ],
    ids=["not-json", "not-a-list", "bad-effect", "bad-subject-type", "unknown-role",
         "empty-value", "missing-value", "too-many"],
)
def test_malformed_access_rules_are_rejected(
    client, sign_in_as, services, storage_dir, migrated_engine, raw
):
    sign_in_as("user_admin")

    response = client.post(
        "/documents",
        files={"file": ("report.pdf", PDF, "application/pdf")},
        data={"owning_department": "finance", "access_rules": raw},
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid access rules"}
    assert stored_files(storage_dir) == []
    assert document_count(migrated_engine) == 0


# an authorized caller gets a 422 naming the problem, with nothing stored
# or audited (regression: missing fields used to be rejected by FastAPI)
@pytest.mark.parametrize(
    ("files", "data", "detail"),
    [
        ({"file": ("report.pdf", PDF, "application/pdf")}, {"owning_department": "finance"},
         "Invalid access rules"),
        ({"file": ("report.pdf", PDF, "application/pdf")},
         {"owning_department": "finance", "access_rules": ""}, "Invalid access rules"),
        ({"file": ("report.pdf", PDF, "application/pdf")}, {"access_rules": "[]"},
         "Invalid owning department"),
        ({"file": ("report.pdf", PDF, "application/pdf")},
         {"owning_department": "", "access_rules": "[]"}, "Invalid owning department"),
        ({"other": ("report.pdf", PDF, "application/pdf")},
         {"owning_department": "finance", "access_rules": "[]"}, "File is required"),
        (None, {"file": "not a file", "owning_department": "finance", "access_rules": "[]"},
         "File is required"),
    ],
    ids=["no-rules", "empty-rules", "no-department", "empty-department", "no-file",
         "file-as-text"],
)
def test_authorized_caller_with_missing_or_empty_fields_gets_422(
    client, sign_in_as, services, storage_dir, migrated_engine, files, data, detail
):
    sign_in_as("user_admin")

    response = client.post("/documents", files=files, data=data)

    assert response.status_code == 422
    assert response.json() == {"detail": detail}
    assert response.headers["Cache-Control"] == "no-store"
    assert stored_files(storage_dir) == []
    assert audit_trail(migrated_engine) == []


# file checks


def test_file_over_the_limit_is_rejected(client, sign_in_as, services, storage_dir, migrated_engine):
    sign_in_as("user_admin")

    response = upload(client, content=PDF + b"x" * (LIMIT - len(PDF) + 1))

    assert response.status_code == 413
    assert response.json() == {"detail": "File exceeds the maximum upload size"}
    assert stored_files(storage_dir) == []
    assert document_count(migrated_engine) == 0


def test_file_exactly_at_the_limit_is_accepted(client, sign_in_as, services):
    sign_in_as("user_admin")

    response = upload(client, content=PDF + b"x" * (LIMIT - len(PDF)))

    assert response.status_code == 201
    assert response.json()["size_bytes"] == LIMIT


@pytest.mark.parametrize(
    ("filename", "content", "detail"),
    [
        ("empty.pdf", b"", "File is empty"),
        ("program.exe", b"MZ...", "Unsupported file type"),
        ("fake.pdf", b"not a pdf", "Not a valid PDF"),
        ("fake.docx", b"%PDF-1.7", "Not a valid Office file"),
        ("x" * 252 + ".pdf", PDF, "File name is too long"),
    ],
)
def test_invalid_files_are_rejected_and_never_stored(
    client, sign_in_as, services, storage_dir, migrated_engine, filename, content, detail
):
    sign_in_as("user_admin")

    response = upload(client, filename=filename, content=content)

    assert response.status_code == 422
    assert response.json() == {"detail": detail}
    assert stored_files(storage_dir) == []
    assert document_count(migrated_engine) == 0


def test_filename_keeps_only_its_last_path_segment(client, sign_in_as, services):
    sign_in_as("user_admin")

    response = upload(client, filename="../../secret/report.pdf")

    assert response.json()["filename"] == "report.pdf"


def test_declared_content_type_is_not_trusted(client, sign_in_as, services):
    sign_in_as("user_admin")

    response = client.post(
        "/documents",
        files={"file": ("notes.txt", b"plain text", "application/pdf")},
        data={"owning_department": "finance", "access_rules": "[]"},
    )

    assert response.json()["content_type"] == "text/plain"


# malware scanning fails closed


def test_infected_file_is_blocked_and_audited(
    client, sign_in_as, services, storage_dir, migrated_engine
):
    services(scanner=Scanner(ScanVerdict.INFECTED))
    sign_in_as("user_manager")

    response = upload(client)

    assert response.status_code == 422
    assert response.json() == {"detail": "File was blocked by malware scanning"}
    assert response.headers["Cache-Control"] == "no-store"
    assert stored_files(storage_dir) == []
    assert document_count(migrated_engine) == 0
    assert audit_trail(migrated_engine) == [("user_manager", "document.upload_blocked", "denied")]


@pytest.mark.parametrize(
    "scanner",
    [Scanner(ScanVerdict.ERROR), Scanner(error=TimeoutError("scanner timed out"))],
    ids=["scanner-error", "scanner-raises"],
)
def test_unscanned_file_is_refused_with_503_and_audited(
    client, sign_in_as, services, storage_dir, migrated_engine, scanner
):
    services(scanner=scanner)
    sign_in_as("user_manager")

    response = upload(client)

    assert response.status_code == 503
    assert response.json() == {"detail": "File could not be scanned. Try again later."}
    assert stored_files(storage_dir) == []
    assert document_count(migrated_engine) == 0
    assert audit_trail(migrated_engine) == [("user_manager", "document.scan_failed", "denied")]


def test_denied_upload_is_never_scanned(client, sign_in_as, services):
    scanner = services().scanner
    sign_in_as("user_employee")

    upload(client)

    assert scanner.scanned == 0


def test_missing_scanner_or_storage_configuration_refuses_uploads(
    client, sign_in_as, monkeypatch, migrated_engine
):
    monkeypatch.setenv("CLAMAV_HOST", "")
    sign_in_as("user_admin")

    response = upload(client)

    assert response.status_code == 503
    assert response.json() == {"detail": "Uploads are not available"}
    assert document_count(migrated_engine) == 0


# failures after scanning leave nothing behind


def test_storage_failure_saves_nothing(client, sign_in_as, services, migrated_engine):
    services(storage=BrokenStorage())
    sign_in_as("user_admin")

    with pytest.raises(OSError):
        upload(client)

    assert document_count(migrated_engine) == 0
    assert audit_trail(migrated_engine) == []


class FailingCommitSession(Session):
    def commit(self):
        raise RuntimeError("database unavailable")


def test_commit_failure_removes_the_stored_file(
    client, sign_in_as, services, storage_dir, migrated_engine
):
    def failing_session():
        with FailingCommitSession(migrated_engine) as session:
            yield session

    app.dependency_overrides[get_session] = failing_session
    sign_in_as("user_admin")

    with pytest.raises(RuntimeError):
        upload(client)

    assert stored_files(storage_dir) == []
    assert document_count(migrated_engine) == 0
    assert audit_trail(migrated_engine) == []


class FailingCommitAndRollbackSession(FailingCommitSession):
    def rollback(self):
        raise RuntimeError("connection lost")


# a broken connection often fails the rollback too; the file must still go,
# and the commit error is the one reported, with the rollback failure noted
def test_stored_file_is_deleted_even_if_rollback_also_fails(
    client, sign_in_as, services, storage_dir, migrated_engine
):
    def failing_session():
        with FailingCommitAndRollbackSession(migrated_engine) as session:
            yield session

    app.dependency_overrides[get_session] = failing_session
    sign_in_as("user_admin")

    with pytest.raises(RuntimeError, match="database unavailable") as error:
        upload(client)

    assert any("rollback also failed" in note for note in error.value.__notes__)
    assert stored_files(storage_dir) == []
    assert document_count(migrated_engine) == 0


# authorization comes first: an unauthorized caller is denied and audited
# whatever else is wrong with the request (regression, review finding 1)


def test_employee_with_malformed_rules_is_denied_not_rejected(
    client, sign_in_as, services, migrated_engine
):
    sign_in_as("user_employee")

    response = client.post(
        "/documents",
        files={"file": ("report.pdf", PDF, "application/pdf")},
        data={"owning_department": "finance", "access_rules": "not json"},
    )

    assert response.status_code == 403
    assert response.json() == {"detail": "Upload not allowed"}
    assert audit_trail(migrated_engine) == [("user_employee", "document.upload", "denied")]


def test_employee_is_denied_even_when_uploads_are_not_configured(
    client, sign_in_as, monkeypatch, migrated_engine
):
    monkeypatch.setenv("CLAMAV_HOST", "")
    sign_in_as("user_employee")

    response = upload(client)

    assert response.status_code == 403
    assert audit_trail(migrated_engine) == [("user_employee", "document.upload", "denied")]


@pytest.mark.parametrize(
    ("filename", "content", "rules"),
    [
        ("report.pdf", PDF, "not json"),
        ("../", PDF, "[]"),
        ("empty.pdf", b"", "[]"),
        ("program.exe", b"MZ", "[]"),
        ("report.pdf", PDF + b"x" * LIMIT, "[]"),
    ],
    ids=["malformed-rules", "bad-filename", "empty-file", "unsupported-type", "too-large"],
)
def test_manager_outside_their_department_is_denied_whatever_the_input(
    client, sign_in_as, services, storage_dir, migrated_engine, filename, content, rules
):
    scanner = services().scanner
    sign_in_as("user_manager")

    response = client.post(
        "/documents",
        files={"file": (filename, content, "application/pdf")},
        data={"owning_department": "hr", "access_rules": rules},
    )

    assert response.status_code == 403
    assert scanner.scanned == 0
    assert stored_files(storage_dir) == []
    assert audit_trail(migrated_engine) == [("user_manager", "document.upload", "denied")]


def test_manager_rules_out_of_scope_are_denied_before_configuration_is_needed(
    client, sign_in_as, monkeypatch, migrated_engine
):
    monkeypatch.setenv("CLAMAV_HOST", "")
    sign_in_as("user_manager")
    hr = {"effect": "allow", "subject_type": "department", "subject_value": "hr"}

    response = upload(client, rules=[hr])

    assert response.status_code == 403
    assert audit_trail(migrated_engine) == [("user_manager", "document.upload", "denied")]


# department and rule values are trimmed; blank values are rejected


def test_padded_department_is_the_managers_own_department(client, sign_in_as, services):
    sign_in_as("user_manager")

    response = upload(client, department="  finance  ")

    assert response.status_code == 201
    assert response.json()["owning_department"] == "finance"


def test_padded_rule_value_matches_the_department(client, sign_in_as, services):
    sign_in_as("user_admin")
    padded = {"effect": "allow", "subject_type": "department", "subject_value": "  finance "}

    document_id = upload(client, rules=[padded]).json()["id"]

    assert document_id in listed_ids(client, sign_in_as, "user_employee")


# missing or empty fields reach authorization too: an Employee is always
# denied and audited (regression: FastAPI used to answer 422 first)
@pytest.mark.parametrize(
    ("files", "data"),
    [
        ({"file": ("report.pdf", PDF, "application/pdf")}, {}),
        ({"file": ("report.pdf", PDF, "application/pdf")},
         {"owning_department": "", "access_rules": ""}),
        (None, {"owning_department": "finance"}),
        (None, {}),
    ],
    ids=["no-fields", "empty-fields", "no-file-no-rules", "empty-body"],
)
def test_employee_with_missing_or_empty_fields_is_denied_and_audited(
    client, sign_in_as, services, migrated_engine, files, data
):
    sign_in_as("user_employee")

    response = client.post("/documents", files=files, data=data)

    assert response.status_code == 403
    assert response.json() == {"detail": "Upload not allowed"}
    assert response.headers["Cache-Control"] == "no-store"
    assert audit_trail(migrated_engine) == [("user_employee", "document.upload", "denied")]


def test_manager_without_a_department_is_denied_and_audited(client, sign_in_as, services, migrated_engine):
    sign_in_as("user_manager")

    response = client.post(
        "/documents", files={"file": ("report.pdf", PDF, "application/pdf")}, data={}
    )

    assert response.status_code == 403
    assert audit_trail(migrated_engine) == [("user_manager", "document.upload", "denied")]


@pytest.mark.parametrize("department", ["   ", "x" * 256])
def test_blank_or_overlong_department_is_rejected_for_super_admin(
    client, sign_in_as, services, storage_dir, migrated_engine, department
):
    sign_in_as("user_admin")

    response = upload(client, department=department, rules=[])

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid owning department"}
    assert stored_files(storage_dir) == []
    assert audit_trail(migrated_engine) == []


def test_blank_department_is_denied_for_a_manager(client, sign_in_as, services, migrated_engine):
    sign_in_as("user_manager")

    assert upload(client, department="   ", rules=[]).status_code == 403
    assert audit_trail(migrated_engine) == [("user_manager", "document.upload", "denied")]


def test_blank_rule_value_is_rejected(client, sign_in_as, services):
    sign_in_as("user_admin")
    blank = {"effect": "allow", "subject_type": "department", "subject_value": "   "}

    response = upload(client, rules=[blank])

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid access rules"}


# the harmless EICAR antivirus test string, assembled at run time so this
# file never contains it (as in tests/documents/test_clamav_live.py)
EICAR = (
    "X5O!P%@AP[4\\PZX54(P^)7CC)7}$"
    + "EICAR-STANDARD-"
    + "ANTIVIRUS-TEST-FILE!$H+H*"
).encode()


# end to end with the real ClamAV container (compose.yaml); skipped unless
# CLAMAV_HOST is set, like tests/documents/test_clamav_live.py
@pytest.mark.skipif(not os.environ.get("CLAMAV_HOST"), reason="needs a running ClamAV")
def test_eicar_upload_is_blocked_by_the_real_scanner(
    client, sign_in_as, services, storage_dir, migrated_engine
):
    settings = get_clamav_settings()
    services(scanner=ClamAvScanner(settings.host, settings.port, settings.timeout_seconds))
    sign_in_as("user_admin")

    clean = upload(client, filename="notes.txt", content=b"synthetic clean text")
    blocked = upload(client, filename="eicar.txt", content=EICAR)

    assert clean.status_code == 201
    assert blocked.status_code == 422
    assert len(stored_files(storage_dir)) == 1
    assert document_count(migrated_engine) == 1
