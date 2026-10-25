import os
import re
import secrets
import tempfile
from pathlib import Path

STORAGE_KEY = re.compile(r"[0-9a-f]{32}")


class InvalidStorageKey(ValueError):
    pass


# implements the DocumentStorage port on the local filesystem, for
# development and tests only: files are NOT encrypted, so only synthetic
# documents may be stored until the encryption milestone (decisions 0012)
class LocalDocumentStorage:
    def __init__(self, root: Path):
        self._root = root
        self._root.mkdir(mode=0o700, parents=True, exist_ok=True)

    # stores content under a random key that never depends on the uploaded
    # filename. The write is atomic: a temporary file is renamed into place,
    # so a crash cannot leave a partial document under a real key
    def put(self, content: bytes) -> str:
        key = secrets.token_hex(16)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=self._root, prefix=".tmp-", delete=False
            ) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(content)
                temporary.flush()
                os.fsync(temporary.fileno())
            os.chmod(temporary_path, 0o600)
            os.replace(temporary_path, self._path_for(key))
        except BaseException:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
            raise
        return key

    # the stored bytes; FileNotFoundError when the file is gone
    def get(self, storage_key: str) -> bytes:
        return self._path_for(storage_key).read_bytes()

    def exists(self, storage_key: str) -> bool:
        return self._path_for(storage_key).exists()

    # removes a stored file; deleting a missing file is not an error, so
    # cleanup can safely be repeated
    def delete(self, storage_key: str) -> None:
        self._path_for(storage_key).unlink(missing_ok=True)

    # only well-formed keys map to paths, and the path must stay inside the
    # storage root, so a tampered key can never reach other files
    def _path_for(self, storage_key: str) -> Path:
        if not STORAGE_KEY.fullmatch(storage_key):
            raise InvalidStorageKey("Invalid storage key")
        path = self._root / storage_key
        if path.resolve().parent != self._root.resolve():
            raise InvalidStorageKey("Invalid storage key")
        return path
