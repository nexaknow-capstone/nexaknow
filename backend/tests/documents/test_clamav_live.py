import os

import pytest

from app.documents.adapters.outbound.scanning.clamav_scanner import ClamAvScanner
from app.documents.application.ports import ScanVerdict
from app.documents.infrastructure.config import get_clamav_settings

# runs against a real clamd (compose.yaml service "clamav"); skipped unless
# CLAMAV_HOST is set, like the database tests and TEST_DATABASE_URL
pytestmark = pytest.mark.skipif(
    not os.environ.get("CLAMAV_HOST"), reason="needs a running ClamAV (CLAMAV_HOST)"
)

# the standard, harmless EICAR antivirus test string, assembled at run time
# so this source file never contains it and is not quarantined on disk
EICAR = (
    "X5O!P%@AP[4\\PZX54(P^)7CC)7}$"
    + "EICAR-STANDARD-"
    + "ANTIVIRUS-TEST-FILE!$H+H*"
).encode()


@pytest.fixture
def scanner():
    settings = get_clamav_settings()
    return ClamAvScanner(settings.host, settings.port, settings.timeout_seconds)


def test_clean_content_is_clean(scanner):
    assert scanner.scan(b"%PDF-1.7 synthetic NexaKnow test document") is ScanVerdict.CLEAN


def test_eicar_test_file_is_infected(scanner):
    assert len(EICAR) == 68
    assert scanner.scan(EICAR) is ScanVerdict.INFECTED


# proves docker/clamav/clamd.conf is in effect: StreamMaxLength 30M refuses
# larger streams, and that refusal must never count as clean
def test_stream_above_the_configured_limit_is_an_error(scanner):
    assert scanner.scan(b"\0" * (31 * 1024 * 1024)) is ScanVerdict.ERROR


# a 25 MB upload (our maximum) must still be scanned, not refused
def test_maximum_upload_size_is_scanned(scanner):
    assert scanner.scan(b"a" * (25 * 1024 * 1024)) is ScanVerdict.CLEAN
