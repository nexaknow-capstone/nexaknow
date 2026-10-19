import os
from pathlib import Path

import pytest
from dotenv import load_dotenv

from app.documents.adapters.outbound.storage.local_storage import (
    InvalidStorageKey,
    LocalDocumentStorage,
)
from app.documents.infrastructure.config import (
    ClamAvSettings,
    DocumentConfigurationError,
    get_clamav_settings,
    get_document_storage_dir,
    get_max_upload_bytes,
)

# storage adapter (temporary folders only; files are synthetic)


@pytest.fixture
def storage(tmp_path):
    return LocalDocumentStorage(tmp_path / "documents")


def test_content_is_stored_under_a_random_hex_key(storage, tmp_path):
    key = storage.put(b"synthetic content")

    assert len(key) == 32 and all(c in "0123456789abcdef" for c in key)
    assert (tmp_path / "documents" / key).read_bytes() == b"synthetic content"


def test_each_upload_gets_its_own_key(storage):
    assert storage.put(b"same") != storage.put(b"same")


def test_no_temporary_files_are_left_behind(storage, tmp_path):
    key = storage.put(b"content")

    assert [p.name for p in (tmp_path / "documents").iterdir()] == [key]


def test_failed_write_leaves_no_partial_file(storage, tmp_path, monkeypatch):
    def failing_replace(source, destination):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", failing_replace)

    with pytest.raises(OSError):
        storage.put(b"content")

    assert list((tmp_path / "documents").iterdir()) == []


def test_delete_removes_the_file_and_can_be_repeated(storage, tmp_path):
    key = storage.put(b"content")

    storage.delete(key)
    storage.delete(key)

    assert not (tmp_path / "documents" / key).exists()


@pytest.mark.parametrize(
    "key",
    ["../outside", "..\\outside", "/etc/passwd", "ABCDEF0123456789ABCDEF0123456789", "abc", ""],
)
def test_malformed_keys_never_reach_the_filesystem(storage, tmp_path, key):
    outside = tmp_path / "outside"
    outside.write_text("must survive")

    with pytest.raises(InvalidStorageKey):
        storage.delete(key)

    assert outside.read_text() == "must survive"


def test_storage_root_is_created_when_missing(tmp_path):
    LocalDocumentStorage(tmp_path / "new" / "documents").put(b"x")

    assert (tmp_path / "new" / "documents").is_dir()


# DOCUMENT_STORAGE_DIR configuration


def test_storage_dir_is_required(monkeypatch):
    monkeypatch.setenv("DOCUMENT_STORAGE_DIR", "")

    with pytest.raises(DocumentConfigurationError):
        get_document_storage_dir()


def test_braced_environment_variables_are_expanded(monkeypatch, tmp_path):
    monkeypatch.setenv("NEXAKNOW_TEST_BASE", str(tmp_path))
    monkeypatch.setenv("DOCUMENT_STORAGE_DIR", "${NEXAKNOW_TEST_BASE}/NexaKnow/documents")

    assert get_document_storage_dir() == tmp_path / "NexaKnow" / "documents"


@pytest.mark.skipif(os.name != "nt", reason="%VAR% syntax is expanded on Windows only")
def test_windows_style_variables_are_expanded(monkeypatch, tmp_path):
    monkeypatch.setenv("NEXAKNOW_TEST_BASE", str(tmp_path))
    monkeypatch.setenv("DOCUMENT_STORAGE_DIR", r"%NEXAKNOW_TEST_BASE%\NexaKnow\documents")

    assert get_document_storage_dir() == tmp_path / "NexaKnow" / "documents"


@pytest.mark.parametrize(
    "value", [r"%NEXAKNOW_UNSET_VARIABLE%\documents", "${NEXAKNOW_UNSET_VARIABLE}/documents"]
)
def test_unset_variable_is_rejected_not_used_literally(monkeypatch, value):
    monkeypatch.delenv("NEXAKNOW_UNSET_VARIABLE", raising=False)
    monkeypatch.setenv("DOCUMENT_STORAGE_DIR", value)

    with pytest.raises(DocumentConfigurationError):
        get_document_storage_dir()


def test_relative_path_is_rejected(monkeypatch):
    monkeypatch.setenv("DOCUMENT_STORAGE_DIR", "documents")

    with pytest.raises(DocumentConfigurationError):
        get_document_storage_dir()


# the exact .env.example line must survive .env parsing (backslashes kept,
# %LOCALAPPDATA% left for the app to expand) and resolve to a real folder
@pytest.mark.skipif(os.name != "nt", reason="%LOCALAPPDATA% exists on Windows only")
def test_env_example_storage_line_resolves_outside_the_repository(monkeypatch, tmp_path):
    example = Path(__file__).resolve().parents[3] / ".env.example"
    line = next(
        entry for entry in example.read_text().splitlines()
        if entry.startswith("DOCUMENT_STORAGE_DIR=")
    )
    env_file = tmp_path / ".env"
    env_file.write_text(line + "\n")
    unset_storage_dir(monkeypatch)

    load_dotenv(env_file, override=False)

    resolved = get_document_storage_dir()
    assert resolved == Path(os.environ["LOCALAPPDATA"]) / "NexaKnow" / "documents"
    assert "OneDrive" not in str(resolved)


def unset_storage_dir(monkeypatch) -> None:
    # set first so pytest restores the original state afterwards
    monkeypatch.setenv("DOCUMENT_STORAGE_DIR", "placeholder")
    monkeypatch.delenv("DOCUMENT_STORAGE_DIR")


# ClamAV settings


def test_clamav_host_is_required(monkeypatch):
    monkeypatch.setenv("CLAMAV_HOST", "")

    with pytest.raises(DocumentConfigurationError):
        get_clamav_settings()


def test_clamav_settings_have_safe_defaults(monkeypatch):
    monkeypatch.setenv("CLAMAV_HOST", "127.0.0.1")
    monkeypatch.delenv("CLAMAV_PORT", raising=False)
    monkeypatch.delenv("CLAMAV_TIMEOUT_SECONDS", raising=False)

    assert get_clamav_settings() == ClamAvSettings("127.0.0.1", 3310, 60.0)


@pytest.mark.parametrize(
    ("port", "timeout"), [("not-a-port", "60"), ("70000", "60"), ("3310", "0"), ("3310", "x")]
)
def test_invalid_clamav_settings_are_rejected(monkeypatch, port, timeout):
    monkeypatch.setenv("CLAMAV_HOST", "127.0.0.1")
    monkeypatch.setenv("CLAMAV_PORT", port)
    monkeypatch.setenv("CLAMAV_TIMEOUT_SECONDS", timeout)

    with pytest.raises(DocumentConfigurationError):
        get_clamav_settings()


# maximum upload size


def test_max_upload_size_defaults_to_25_mib(monkeypatch):
    monkeypatch.delenv("DOCUMENT_MAX_UPLOAD_BYTES", raising=False)

    assert get_max_upload_bytes() == 26214400


def test_max_upload_size_is_configurable(monkeypatch):
    monkeypatch.setenv("DOCUMENT_MAX_UPLOAD_BYTES", "1024")

    assert get_max_upload_bytes() == 1024


@pytest.mark.parametrize("value", ["25MB", "1.5", "0", "-1"])
def test_invalid_max_upload_size_is_rejected(monkeypatch, value):
    monkeypatch.setenv("DOCUMENT_MAX_UPLOAD_BYTES", value)

    with pytest.raises(DocumentConfigurationError):
        get_max_upload_bytes()
