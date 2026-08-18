"""File storage abstraction.

Phase 2 stores original uploaded bytes on the local filesystem so documents can
be re-extracted on reprocess. Storage keys are built from UUIDs and a validated
extension (never from the user-supplied filename), so path traversal is not
possible. The interface is intentionally small so a hosted backend (e.g. Supabase
Storage) can replace it later without touching callers.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from app.core.config import settings


class LocalFileStorage:
    def __init__(self, base_dir: str) -> None:
        self._base = Path(base_dir).resolve()
        self._base.mkdir(parents=True, exist_ok=True)

    def save(self, key: str, data: bytes) -> str:
        """Write bytes at `key` (a relative path); returns the key."""
        dest = self._resolve(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return key

    def read(self, key: str) -> bytes:
        return self._resolve(key).read_bytes()

    def abs_path(self, key: str) -> str:
        return str(self._resolve(key))

    def delete(self, key: str) -> None:
        path = self._resolve(key)
        if path.exists():
            path.unlink()

    def delete_prefix(self, key_prefix: str) -> None:
        """Recursively delete everything under a key prefix (best-effort)."""
        target = self._resolve(key_prefix)
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)

    def _resolve(self, key: str) -> Path:
        # Guard against traversal: the resolved path must stay under the base.
        path = (self._base / key).resolve()
        if not str(path).startswith(str(self._base)):
            raise ValueError("Invalid storage key")
        return path


def get_file_storage() -> LocalFileStorage:
    """Return the configured file storage backend."""
    return LocalFileStorage(settings.upload_dir)
