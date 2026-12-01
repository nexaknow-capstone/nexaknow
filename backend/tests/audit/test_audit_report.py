import csv
import io
import re
import zipfile
from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from openpyxl import load_workbook

from app.audit.adapters.outbound.report.labels import (
    action_label,
    actor_label,
    department_label,
    target_label,
)
from app.audit.adapters.outbound.report.writers import COLUMNS, protect, to_csv, to_xlsx
from app.audit.application.export_audit_events import AuditReport
from app.audit.application.ports import AuditFilter, ReportLookups
from app.audit.domain.events import AuditEvent, AuditOutcome

# what a report shows (docs/decisions/0036): readable values only, no user
# id, document id or stored action name, and no cell a spreadsheet would
# run as a formula

DOC = "6eaf0a18-7d4d-42ed-8228-3fad93da169d"
DELETED = "7b1c2d3e-4f5a-4b6c-8d7e-9f0a1b2c3d4e"
GONE = "1c2d3e4f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
LOOKUPS = ReportLookups(
    people={"user_alex": "Alex Reyes", "user_unnamed": None, "user_eve": "=cmd|' /C calc'!A0"},
    documents={DOC: "Q3 Budget.pdf", "8d9e0f1a-2b3c-4d5e-8f6a-7b8c9d0e1f2a": "@SUM(1+1)\u0001.pdf"},
    deleted_documents={DELETED: "Old Policy.pdf"},
)
AT = datetime(2026, 11, 30, 9, 15, 30, tzinfo=UTC)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def event(action, target=None, outcome=AuditOutcome.SUCCESS, actor="user_alex", department="it", minutes=0):
    return AuditEvent(uuid4(), AT - timedelta(minutes=minutes), actor, action, outcome, target, department)


def report(events, audit_filter=AuditFilter()):
    return AuditReport(events, audit_filter, AT, "Alex Reyes", LOOKUPS)


# labels


@pytest.mark.parametrize(
    ("action", "label"),
    [
        ("document.approve", "Document approved"),
        ("audit.export", "Audit report generated"),
        ("document.archive_old_version", "Document archive old version"),
    ],
)
def test_actions_read_as_labels_or_words(action, label):
    assert action_label(action) == label


@pytest.mark.parametrize(
    ("department", "label"),
    [("it", "IT"), ("hr", "HR"), ("finance", "Finance"), ("customer_support", "Customer Support"),
     ("it-operations", "IT Operations"), (None, "Not recorded")],
)
def test_departments_read_as_labels(department, label):
    assert department_label(department) == label


@pytest.mark.parametrize(
    ("actor", "label"),
    [("user_alex", "Alex Reyes"), ("user_unnamed", "Name not set"), ("user_gone", "Unknown user"),
     ("system:retention", "System")],
)
def test_actors_read_as_names(actor, label):
    assert actor_label(actor, LOOKUPS) == label


@pytest.mark.parametrize(
    ("audited", "label"),
    [
        (event("ai.ask"), "—"),
        (event("document.download", DOC), "Q3 Budget.pdf"),
        (event("document.restore", DELETED), "Old Policy.pdf (deleted)"),
        (event("document.purge", GONE), "Document no longer available"),
        (event("knowledge.reindex", DOC), "Q3 Budget.pdf"),
        (event("document.approve_deletion_request", DOC), "Q3 Budget.pdf"),
        (event("document.reject_deletion_request", DOC, AuditOutcome.DENIED), "A deletion request"),
        (event("user.access_change", "user_alex"), "Alex Reyes"),
        (event("user.enable", "user_unnamed"), "A user without a name"),
        (event("user.disable", "user_gone"), "A user no longer listed"),
        (event("user.id_correction_from", "user_old"), "A former account id"),
        (event("ai.conversation_delete", DOC), "A conversation"),
        (event("document.archive", DOC), "Not shown here"),
    ],
)
def test_targets_read_as_names_or_plain_descriptions(audited, label):
    assert target_label(audited, LOOKUPS) == label


@pytest.mark.parametrize(
    ("value", "protected"),
    [("=1+1", "'=1+1"), ("+1", "'+1"), ("-1", "'-1"), ("@SUM(A1)", "'@SUM(A1)"),
     ("\tx", "'\tx"), ("\rx", "'\rx"), ("Q3 Budget.pdf", "Q3 Budget.pdf"), ("—", "—")],
)
def test_values_a_spreadsheet_would_run_are_neutralised(value, protected):
    assert protect(value) == protected


# the files


EVENTS = [
    event("document.download", DOC, minutes=0),
    event("document.approve_deletion_request", "8d9e0f1a-2b3c-4d5e-8f6a-7b8c9d0e1f2a", minutes=1),
    event("user.access_change", "user_eve", AuditOutcome.DENIED, actor="user_eve", department=None, minutes=2),
]


def csv_rows(data: bytes) -> list[list[str]]:
    assert data.startswith("﻿".encode())  # read as UTF-8 by spreadsheets
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))


def test_the_csv_holds_every_event_as_readable_values():
    rows = csv_rows(to_csv(report(EVENTS)))

    assert rows == [
        list(COLUMNS),
        ["2026-11-30 09:15:30", "Alex Reyes", "IT", "Document downloaded", "Success", "Q3 Budget.pdf"],
        ["2026-11-30 09:14:30", "Alex Reyes", "IT", "Deletion request approved", "Success", "'@SUM(1+1)\u0001.pdf"],
        ["2026-11-30 09:13:30", "'=cmd|' /C calc'!A0", "Not recorded", "Role or department changed", "Denied",
         "'=cmd|' /C calc'!A0"],
    ]


def test_an_empty_report_is_a_header_only_csv():
    assert csv_rows(to_csv(report([]))) == [list(COLUMNS)]


def xlsx(data: bytes):
    # a genuine workbook: a ZIP package that openpyxl reads back
    assert zipfile.is_zipfile(io.BytesIO(data))
    return load_workbook(io.BytesIO(data))


def test_the_xlsx_is_a_real_workbook_with_the_events_and_an_about_sheet():
    applied = AuditFilter(
        action="document.download", outcome=AuditOutcome.SUCCESS, actor_id="user_alex", department="it",
        occurred_from=datetime(2026, 11, 1, tzinfo=timezone(timedelta(hours=11))),
        occurred_to=datetime(2026, 12, 1, tzinfo=UTC),
    )
    workbook = xlsx(to_xlsx(report(EVENTS, applied)))

    assert workbook.sheetnames == ["Audit events", "About this report"]
    events = workbook["Audit events"]
    rows = list(events.values)
    assert rows[0] == COLUMNS
    assert events["A1"].font.bold and events.freeze_panes == "A2"
    # a real date cell, in UTC
    assert rows[1][0] == datetime(2026, 11, 30, 9, 15, 30)
    assert rows[1][1:] == ("Alex Reyes", "IT", "Document downloaded", "Success", "Q3 Budget.pdf")
    # protected against formulas, and the control character Excel refuses is dropped
    assert rows[2][5] == "'@SUM(1+1).pdf"
    assert rows[3][1] == "'=cmd|' /C calc'!A0"
    assert all(cell.data_type != "f" for row in events.iter_rows() for cell in row)

    about = dict(list(workbook["About this report"].values)[1:])
    assert about == {
        "Generated (UTC)": "2026-11-30 09:15:30",
        "Generated by": "Alex Reyes",
        "Events": "3",
        "Action": "Document downloaded",
        "Outcome": "Success",
        "Person": "Alex Reyes",
        "Department": "IT",
        "From (UTC)": "2026-10-31 13:00:00",
        "Before (UTC)": "2026-12-01 00:00:00",
    }


def test_without_filters_the_about_sheet_says_every_event():
    about = dict(list(xlsx(to_xlsx(report([])))["About this report"].values)[1:])

    assert about["Filters"] == "None: every event"
    assert about["Events"] == "0"


# nothing a person reading the report should not see: no user id, document
# id, other UUID or stored action name, in either file
def test_neither_file_contains_an_identifier():
    applied = AuditFilter(actor_id="user_alex", action="document.download")
    texts = [
        to_csv(report(EVENTS, applied)).decode("utf-8-sig"),
        "\n".join(
            str(value)
            for sheet in xlsx(to_xlsx(report(EVENTS, applied))).worksheets
            for row in sheet.values for value in row if value is not None
        ),
    ]
    for text in texts:
        assert not UUID.search(text)
        for identifier in ("user_alex", "user_eve", "document.download", "user.access_change",
                           "document.approve_deletion_request"):
            assert identifier not in text
