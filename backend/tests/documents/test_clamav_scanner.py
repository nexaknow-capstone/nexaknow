import socket
import struct
import threading
import time

import pytest

from app.documents.adapters.outbound.scanning.clamav_scanner import ClamAvScanner
from app.documents.application.ports import ScanVerdict

# a minimal fake clamd for these tests only: it speaks the INSTREAM
# protocol, records what it received, and answers as each test scripts it


class FakeClamd:
    def __init__(self, respond):
        self.respond = respond
        self.received_command = b""
        self.received_content = b""
        self.server = socket.create_server(("127.0.0.1", 0))
        self.port = self.server.getsockname()[1]
        self.thread = threading.Thread(target=self._serve_one, daemon=True)
        self.thread.start()

    def _serve_one(self):
        conn, _ = self.server.accept()
        with conn:
            self.received_command = _read_exactly(conn, len(b"zINSTREAM\0"))
            while True:
                (length,) = struct.unpack(">I", _read_exactly(conn, 4))
                if length == 0:
                    break
                self.received_content += _read_exactly(conn, length)
            self.respond(conn)

    def close(self):
        self.server.close()


def _read_exactly(conn, size):
    data = b""
    while len(data) < size:
        chunk = conn.recv(size - len(data))
        if not chunk:
            raise ConnectionError("client closed early")
        data += chunk
    return data


def reply(text: bytes):
    return lambda conn: conn.sendall(text)


@pytest.fixture
def clamd():
    servers = []

    def start(respond):
        server = FakeClamd(respond)
        servers.append(server)
        return server

    yield start
    for server in servers:
        server.close()


def scan_with(server, content=b"synthetic content", timeout=2.0):
    return ClamAvScanner("127.0.0.1", server.port, timeout).scan(content)


def test_clean_reply_is_clean(clamd):
    assert scan_with(clamd(reply(b"stream: OK\0"))) is ScanVerdict.CLEAN


def test_content_is_streamed_completely_in_chunks(clamd):
    server = clamd(reply(b"stream: OK\0"))
    content = bytes(range(256)) * 1000  # larger than one chunk

    scan_with(server, content)
    server.thread.join(timeout=2)

    assert server.received_command == b"zINSTREAM\0"
    assert server.received_content == content


def test_infected_file_is_infected(clamd):
    server = clamd(reply(b"stream: Win.Test.EICAR_HDB-1 FOUND\0"))

    assert scan_with(server) is ScanVerdict.INFECTED


@pytest.mark.parametrize(
    "answer",
    [
        b"stream: Heuristics.Limits.Exceeded.MaxFileSize FOUND\0",
        b"stream: Heuristics.Limits.Exceeded.MaxRecursion FOUND\0",
        b"stream: Heuristics.Encrypted.Zip FOUND\0",
        b"stream: Heuristics.Encrypted.PDF FOUND\0",
    ],
)
def test_incomplete_scan_alerts_are_errors_not_clean(clamd, answer):
    assert scan_with(clamd(reply(answer))) is ScanVerdict.ERROR


def test_stream_size_limit_error_is_an_error(clamd):
    server = clamd(reply(b"INSTREAM size limit exceeded. ERROR\0"))

    assert scan_with(server) is ScanVerdict.ERROR


@pytest.mark.parametrize(
    "answer",
    [
        b"stream: OK",  # no terminator: reply incomplete
        b"stream: ok\0",
        b"stream: OK extra\0",
        b"stream:  FOUND\0",
        b"PONG\0",
        b"\xff\xfe\0",  # not UTF-8
        b"x" * 5000,  # oversized, never terminated
        b"",  # closes without replying
    ],
)
def test_malformed_or_missing_replies_are_errors(clamd, answer):
    assert scan_with(clamd(reply(answer))) is ScanVerdict.ERROR


def test_scanner_that_never_answers_times_out_as_an_error(clamd):
    server = clamd(lambda conn: time.sleep(1.5))

    started = time.monotonic()
    verdict = scan_with(server, timeout=0.3)

    assert verdict is ScanVerdict.ERROR
    assert time.monotonic() - started < 1.4


def test_unreachable_scanner_is_an_error():
    with socket.create_server(("127.0.0.1", 0)) as probe:
        free_port = probe.getsockname()[1]
    # nothing listens on free_port any more

    assert ClamAvScanner("127.0.0.1", free_port, 1.0).scan(b"x") is ScanVerdict.ERROR
