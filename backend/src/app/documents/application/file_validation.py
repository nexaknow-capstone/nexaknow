import io
import re
import zipfile
from pathlib import PurePath

# the formats accepted in this slice (docs/decisions/0011); Office files are
# ZIP archives, identified by the main part each format must contain
PDF = "application/pdf"
TEXT_TYPES = {".txt": "text/plain", ".csv": "text/csv"}
OFFICE_TYPES = {
    ".docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document",
              "word/document.xml"),
    ".xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
              "xl/workbook.xml"),
    ".pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation",
              "ppt/presentation.xml"),
}


class InvalidUpload(Exception):
    pass


class FileTooLarge(Exception):
    pass


# checks size, extension and the file's actual content; the client's
# declared content type is never trusted. Returns the content type to store
def validate_upload(filename: str, content: bytes, max_bytes: int) -> str:
    if not content:
        raise InvalidUpload("File is empty")
    if len(content) > max_bytes:
        raise FileTooLarge(max_bytes)

    extension = PurePath(filename).suffix.lower()
    if extension == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise InvalidUpload("Not a valid PDF")
        return PDF
    if extension in TEXT_TYPES:
        _check_text(content)
        return TEXT_TYPES[extension]
    if extension in OFFICE_TYPES:
        content_type, main_part = OFFICE_TYPES[extension]
        _check_office(content, main_part)
        return content_type
    raise InvalidUpload("Unsupported file type")


def _check_text(content: bytes) -> None:
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise InvalidUpload("Text files must be UTF-8") from None
    if "\x00" in text:
        raise InvalidUpload("Text files cannot contain binary data")


# reads only the archive's file list; nothing is decompressed here
def _check_office(content: bytes, main_part: str) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile:
        raise InvalidUpload("Not a valid Office file") from None
    if "[Content_Types].xml" not in names or main_part not in names:
        raise InvalidUpload("Not a valid Office file")


MAX_FILENAME_LENGTH = 255
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")


# the display name kept for a document: only the last path segment of what
# the browser sent (either separator), trimmed. Files are stored under
# random keys, so this name never reaches the filesystem
def normalize_filename(raw: str | None) -> str:
    name = re.split(r"[\\/]", raw or "")[-1].strip()
    if not name or name in {".", ".."}:
        raise InvalidUpload("File name is missing")
    if len(name) > MAX_FILENAME_LENGTH:
        raise InvalidUpload("File name is too long")
    if CONTROL_CHARACTERS.search(name):
        raise InvalidUpload("File name contains invalid characters")
    return name
