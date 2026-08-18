"""Document object-storage abstraction.

Original uploaded files are persisted through a small, storage-agnostic interface
so the application is never coupled to a concrete backend:

- ``SupabaseStorage`` — the production backend. Persists objects in a private
  Supabase Storage bucket via the Storage REST API using the service-role key
  (backend-only; never exposed to the frontend). Files survive Render
  redeploys/restarts because they live in Supabase, not on the local disk.
- ``InMemoryStorage`` — an ephemeral, dependency-free backend used by the test
  suite and for offline local development.

Storage keys are built from UUIDs and a validated extension (never the
user-supplied filename), so path traversal is not possible.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("ninenine.storage")


class StorageError(Exception):
    """Raised when the storage backend cannot complete an operation."""


@runtime_checkable
class DocumentStorage(Protocol):
    """Persist and retrieve original document bytes by key."""

    def save(self, key: str, data: bytes) -> str: ...
    def read(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...
    def delete_prefix(self, key_prefix: str) -> None: ...


# --------------------------------------------------------------------------- #
# In-memory backend (tests / offline dev)
# --------------------------------------------------------------------------- #
class InMemoryStorage:
    def __init__(self) -> None:
        self._data: dict[str, bytes] = {}

    def save(self, key: str, data: bytes) -> str:
        self._data[key] = data
        return key

    def read(self, key: str) -> bytes:
        if key not in self._data:
            raise StorageError(f"Object not found: {key}")
        return self._data[key]

    def delete(self, key: str) -> None:
        self._data.pop(key, None)

    def delete_prefix(self, key_prefix: str) -> None:
        prefix = key_prefix.rstrip("/") + "/"
        for key in [k for k in self._data if k == key_prefix or k.startswith(prefix)]:
            self._data.pop(key, None)

    def clear(self) -> None:
        self._data.clear()


# --------------------------------------------------------------------------- #
# Supabase Storage backend (production)
# --------------------------------------------------------------------------- #
class SupabaseStorage:
    def __init__(
        self,
        *,
        url: str,
        service_key: str,
        bucket: str,
        client: httpx.Client | None = None,
    ) -> None:
        if not url or not service_key:
            raise StorageError("Supabase Storage is not configured (URL/service key missing).")
        self._base = url.rstrip("/") + "/storage/v1"
        self._bucket = bucket
        self._key = service_key
        self._client = client or httpx.Client(timeout=30.0)
        self._bucket_ready = False

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self._key}", "apikey": self._key}
        if extra:
            headers.update(extra)
        return headers

    def _ensure_bucket(self) -> None:
        # Best-effort private-bucket creation; ignore "already exists".
        if self._bucket_ready:
            return
        try:
            self._client.post(
                f"{self._base}/bucket",
                headers=self._headers({"Content-Type": "application/json"}),
                json={"id": self._bucket, "name": self._bucket, "public": False},
            )
        except httpx.HTTPError:
            pass
        self._bucket_ready = True

    def save(self, key: str, data: bytes) -> str:
        self._ensure_bucket()
        try:
            resp = self._client.post(
                f"{self._base}/object/{self._bucket}/{key}",
                headers=self._headers(
                    {"x-upsert": "true", "Content-Type": "application/octet-stream"}
                ),
                content=data,
            )
        except httpx.HTTPError as exc:
            raise StorageError("Could not reach object storage.") from exc
        if resp.status_code >= 400:
            logger.error("Supabase upload failed (%s): %s", resp.status_code, key)
            raise StorageError("Failed to store the uploaded file.")
        return key

    def read(self, key: str) -> bytes:
        try:
            resp = self._client.get(
                f"{self._base}/object/{self._bucket}/{key}", headers=self._headers()
            )
        except httpx.HTTPError as exc:
            raise StorageError("Could not reach object storage.") from exc
        if resp.status_code >= 400:
            raise StorageError(f"Object not found: {key}")
        return resp.content

    def delete(self, key: str) -> None:
        try:
            self._client.request(
                "DELETE",
                f"{self._base}/object/{self._bucket}",
                headers=self._headers({"Content-Type": "application/json"}),
                json={"prefixes": [key]},
            )
        except httpx.HTTPError:
            logger.warning("Supabase delete failed for %s (best-effort)", key)

    def delete_prefix(self, key_prefix: str) -> None:
        keys = self._list(key_prefix)
        if not keys:
            return
        try:
            self._client.request(
                "DELETE",
                f"{self._base}/object/{self._bucket}",
                headers=self._headers({"Content-Type": "application/json"}),
                json={"prefixes": keys},
            )
        except httpx.HTTPError:
            logger.warning("Supabase prefix delete failed for %s (best-effort)", key_prefix)

    def _list(self, key_prefix: str) -> list[str]:
        base = key_prefix.rstrip("/")
        try:
            resp = self._client.post(
                f"{self._base}/object/list/{self._bucket}",
                headers=self._headers({"Content-Type": "application/json"}),
                json={"prefix": base + "/", "limit": 1000},
            )
        except httpx.HTTPError:
            return []
        if resp.status_code >= 400:
            return []
        items = resp.json() if resp.content else []
        return [f"{base}/{it['name']}" for it in items if it.get("name")]


# --------------------------------------------------------------------------- #
# Factory (process singleton)
# --------------------------------------------------------------------------- #
_storage: DocumentStorage | None = None


def get_file_storage() -> DocumentStorage:
    """Return the configured storage backend (singleton)."""
    global _storage
    if _storage is None:
        if settings.storage_backend.lower() == "supabase":
            _storage = SupabaseStorage(
                url=settings.supabase_url,
                service_key=settings.supabase_service_role_key,
                bucket=settings.supabase_storage_bucket,
            )
            logger.info("Document storage: Supabase bucket %r", settings.supabase_storage_bucket)
        else:
            _storage = InMemoryStorage()
    return _storage


def reset_file_storage() -> None:
    """Test helper: drop the storage singleton."""
    global _storage
    _storage = None
