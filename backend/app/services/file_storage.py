import hashlib
import uuid
from pathlib import Path

from app.core.config import settings


class LocalFileStorage:
    """Local-disk storage for dev. STORAGE_BACKEND swaps this for an
    S3-compatible client in production without touching callers — every
    caller only ever sees `storage_path` + `save_bytes`/`read_bytes`."""

    def __init__(self):
        self.root = Path(settings.STORAGE_LOCAL_PATH)
        self.root.mkdir(parents=True, exist_ok=True)

    def save_bytes(self, content: bytes, *, subdir: str, original_filename: str) -> tuple[str, str]:
        ext = Path(original_filename).suffix
        key = f"{subdir}/{uuid.uuid4().hex}{ext}"
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        checksum = hashlib.sha256(content).hexdigest()
        return key, checksum

    def read_bytes(self, storage_path: str) -> bytes:
        return (self.root / storage_path).read_bytes()

    def absolute_path(self, storage_path: str) -> Path:
        return self.root / storage_path


def get_storage() -> LocalFileStorage:
    # Single switch point for a future S3-compatible backend.
    return LocalFileStorage()
