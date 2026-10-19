import io
import zipfile

import pytest

from app.documents.application.file_validation import (
    FileTooLarge,
    InvalidUpload,
    normalize_filename,
    validate_upload,
)

LIMIT = 1024


def office_file(*parts: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for part in parts:
            archive.writestr(part, "<xml/>")
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("filename", "content", "content_type"),
    [
        ("report.pdf", b"%PDF-1.7 ...", "application/pdf"),
        ("notes.txt", "café".encode(), "text/plain"),
        ("data.CSV", b"a,b\n1,2\n", "text/csv"),
        ("memo.docx", office_file("[Content_Types].xml", "word/document.xml"),
         "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
        ("sheet.xlsx", office_file("[Content_Types].xml", "xl/workbook.xml"),
         "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
        ("deck.pptx", office_file("[Content_Types].xml", "ppt/presentation.xml"),
         "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    ],
)
def test_supported_files_are_accepted(filename, content, content_type):
    assert validate_upload(filename, content, LIMIT) == content_type


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("script.exe", b"MZ..."),
        ("legacy.doc", b"\xd0\xcf\x11\xe0"),
        ("no-extension", b"%PDF-1.7"),
        ("fake.pdf", b"MZ executable pretending"),
        ("fake.docx", b"%PDF-1.7 not a zip"),
        ("wrong.docx", office_file("[Content_Types].xml", "xl/workbook.xml")),
        ("binary.txt", b"text\x00with nul"),
        ("latin1.csv", "café".encode("latin-1")),
    ],
)
def test_unsupported_or_mismatched_files_are_rejected(filename, content):
    with pytest.raises(InvalidUpload):
        validate_upload(filename, content, LIMIT)


def test_empty_file_is_rejected():
    with pytest.raises(InvalidUpload):
        validate_upload("empty.txt", b"", LIMIT)


def test_file_over_the_limit_is_rejected():
    with pytest.raises(FileTooLarge):
        validate_upload("big.txt", b"x" * (LIMIT + 1), LIMIT)


def test_file_exactly_at_the_limit_is_accepted():
    assert validate_upload("edge.txt", b"x" * LIMIT, LIMIT) == "text/plain"


@pytest.mark.parametrize(
    ("raw", "name"),
    [
        ("report.pdf", "report.pdf"),
        ("  report.pdf  ", "report.pdf"),
        ("../../etc/report.pdf", "report.pdf"),
        ("C:\\Users\\ana\\report.pdf", "report.pdf"),
        ("informe año.pdf", "informe año.pdf"),
    ],
)
def test_filename_keeps_only_the_last_path_segment(raw, name):
    assert normalize_filename(raw) == name


@pytest.mark.parametrize(
    "raw", [None, "", "   ", "folder/", "..", "a/..", "x" * 252 + ".pdf", "bad\x00.pdf", "bad\n.pdf"]
)
def test_missing_long_or_unsafe_filenames_are_rejected(raw):
    with pytest.raises(InvalidUpload):
        normalize_filename(raw)


def test_filename_at_the_length_limit_is_accepted():
    name = "x" * 251 + ".pdf"

    assert normalize_filename(name) == name
