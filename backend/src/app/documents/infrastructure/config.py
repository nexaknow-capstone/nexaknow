import os
import re
from dataclasses import dataclass
from pathlib import Path

# importing the shared config loads the repository-root .env first
from app.shared.infrastructure.config import load_environment

load_environment()

# a %VAR%, $VAR or ${VAR} left after expansion means the variable is unset
UNRESOLVED_VARIABLE = re.compile(r"%[^%]+%|\$\{?\w+\}?")


class DocumentConfigurationError(Exception):
    pass


# where original documents are stored (docs/decisions/0012). Required, with
# no default, so files are never written somewhere unexpected. Environment
# variables such as %LOCALAPPDATA% are expanded; an unresolved variable or
# a relative path is rejected instead of becoming a literal folder name
def get_document_storage_dir() -> Path:
    raw = os.environ.get("DOCUMENT_STORAGE_DIR", "").strip()
    if not raw:
        raise DocumentConfigurationError("DOCUMENT_STORAGE_DIR is not set")
    expanded = os.path.expanduser(os.path.expandvars(raw))
    if UNRESOLVED_VARIABLE.search(expanded):
        raise DocumentConfigurationError(
            "DOCUMENT_STORAGE_DIR contains an environment variable that is not set"
        )
    path = Path(expanded)
    if not path.is_absolute():
        raise DocumentConfigurationError("DOCUMENT_STORAGE_DIR must be an absolute path")
    return path


@dataclass(frozen=True)
class ClamAvSettings:
    host: str
    port: int
    timeout_seconds: float


# the scanner is required: without CLAMAV_HOST uploads are refused, never
# accepted unscanned (docs/decisions/0011)
def get_clamav_settings() -> ClamAvSettings:
    host = os.environ.get("CLAMAV_HOST", "").strip()
    if not host:
        raise DocumentConfigurationError("CLAMAV_HOST is not set")
    try:
        port = int(os.environ.get("CLAMAV_PORT", "3310"))
        timeout = float(os.environ.get("CLAMAV_TIMEOUT_SECONDS", "60"))
    except ValueError:
        raise DocumentConfigurationError("CLAMAV_PORT and CLAMAV_TIMEOUT_SECONDS must be numbers") from None
    if not 0 < port < 65536 or timeout <= 0:
        raise DocumentConfigurationError("CLAMAV_PORT or CLAMAV_TIMEOUT_SECONDS is out of range")
    return ClamAvSettings(host=host, port=port, timeout_seconds=timeout)


# 25 MiB (docs/decisions/0011); frontend/nginx.conf allows a little more
# for the multipart envelope, so this check is the one users see
DEFAULT_MAX_UPLOAD_BYTES = 25 * 1024 * 1024


def get_max_upload_bytes() -> int:
    raw = os.environ.get("DOCUMENT_MAX_UPLOAD_BYTES", "").strip()
    if not raw:
        return DEFAULT_MAX_UPLOAD_BYTES
    try:
        max_bytes = int(raw)
    except ValueError:
        raise DocumentConfigurationError("DOCUMENT_MAX_UPLOAD_BYTES must be a whole number") from None
    if max_bytes <= 0:
        raise DocumentConfigurationError("DOCUMENT_MAX_UPLOAD_BYTES must be positive")
    return max_bytes


DEFAULT_RETENTION_DAYS = 30


# days a soft-deleted document is kept before purge (docs/decisions/0020):
# 30 by default, pending legal and contractual validation
def get_retention_days() -> int:
    raw = os.environ.get("DOCUMENT_RETENTION_DAYS", "").strip()
    if not raw:
        return DEFAULT_RETENTION_DAYS
    try:
        days = int(raw)
    except ValueError:
        raise DocumentConfigurationError("DOCUMENT_RETENTION_DAYS must be a whole number") from None
    if not 1 <= days <= 3650:
        raise DocumentConfigurationError("DOCUMENT_RETENTION_DAYS must be between 1 and 3650")
    return days


# the purge ledger folder (local adapter); None when unset, so purges fail
# closed instead of completing without a ledger entry
def get_purge_ledger_dir() -> Path | None:
    raw = os.environ.get("DOCUMENT_PURGE_LEDGER_DIR", "").strip()
    if not raw:
        return None
    expanded = os.path.expanduser(os.path.expandvars(raw))
    if UNRESOLVED_VARIABLE.search(expanded) or not Path(expanded).is_absolute():
        raise DocumentConfigurationError("DOCUMENT_PURGE_LEDGER_DIR must be an absolute path")
    return Path(expanded)


# the in-process purge worker (0020) is off unless explicitly enabled, and
# stays off in production until the restore drill is done
def purge_worker_enabled() -> bool:
    return os.environ.get("DOCUMENT_PURGE_WORKER_ENABLED", "").strip().lower() == "true"


# daily run time in UTC, "HH:MM"; 15:00 by default, before the 16:00 backup
def get_purge_run_time() -> tuple[int, int]:
    raw = os.environ.get("DOCUMENT_PURGE_RUN_AT_UTC", "15:00").strip()
    try:
        hour, minute = (int(part) for part in raw.split(":"))
    except ValueError:
        raise DocumentConfigurationError("DOCUMENT_PURGE_RUN_AT_UTC must be HH:MM") from None
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise DocumentConfigurationError("DOCUMENT_PURGE_RUN_AT_UTC must be HH:MM")
    return hour, minute
