import re
import socket
import struct

from app.documents.application.ports import ScanVerdict

CHUNK_SIZE = 64 * 1024
MAX_REPLY_BYTES = 4096
FOUND_REPLY = re.compile(r"stream: (.+) FOUND")

# alerts meaning the scan could not be completed rather than that malware
# was found; they are blocked as errors, never treated as clean
INCOMPLETE_SCAN_ALERTS = ("Heuristics.Limits.Exceeded", "Heuristics.Encrypted")


# implements the MalwareScanner port with clamd's INSTREAM command over TCP
# (docs/decisions/0011). Only an exact "stream: OK" reply is CLEAN; every
# failure — connection, timeout, clamd error, malformed or incomplete
# reply — is ERROR, so the caller fails closed
class ClamAvScanner:
    def __init__(self, host: str, port: int, timeout_seconds: float):
        self._address = (host, port)
        self._timeout = timeout_seconds

    def scan(self, content: bytes) -> ScanVerdict:
        try:
            with socket.create_connection(self._address, timeout=self._timeout) as conn:
                conn.sendall(b"zINSTREAM\0")
                for start in range(0, len(content), CHUNK_SIZE):
                    chunk = content[start : start + CHUNK_SIZE]
                    conn.sendall(struct.pack(">I", len(chunk)) + chunk)
                conn.sendall(struct.pack(">I", 0))
                reply = _read_reply(conn)
        except OSError:  # includes refused connections and timeouts
            return ScanVerdict.ERROR
        return _verdict(reply)


# reads clamd's reply up to its NUL terminator; a missing terminator means
# the reply is incomplete
def _read_reply(conn: socket.socket) -> bytes | None:
    reply = b""
    while b"\0" not in reply:
        data = conn.recv(1024)
        if not data or len(reply) + len(data) > MAX_REPLY_BYTES:
            return None
        reply += data
    return reply.split(b"\0", 1)[0]


def _verdict(reply: bytes | None) -> ScanVerdict:
    if reply is None:
        return ScanVerdict.ERROR
    try:
        text = reply.decode("utf-8")
    except UnicodeDecodeError:
        return ScanVerdict.ERROR
    if text == "stream: OK":
        return ScanVerdict.CLEAN
    found = FOUND_REPLY.fullmatch(text)
    if found is None:
        return ScanVerdict.ERROR
    if found.group(1).startswith(INCOMPLETE_SCAN_ALERTS):
        return ScanVerdict.ERROR
    return ScanVerdict.INFECTED
