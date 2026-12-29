"""File storage behind one interface (SPEC §7): LocalStorage for dev, S3Storage for production.

Keys are slash-separated paths without an extension, e.g. `uploads/<user-id>/<uuid>`. An image
key has two files: `<key>.webp` (full size, ≤1600 px) and `<key>_thumb.webp` (≤400 px).
"""

import asyncio
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from app.core.config import Settings, get_settings


def full_name(key: str) -> str:
    return f"{key}.webp"


def thumb_name(key: str) -> str:
    return f"{key}_thumb.webp"


class StorageBackend(Protocol):
    async def put(self, name: str, data: bytes, content_type: str) -> None: ...

    async def get(self, name: str) -> bytes | None: ...

    async def exists(self, name: str) -> bool: ...

    async def delete(self, name: str) -> None: ...

    def url(self, name: str) -> str: ...


class LocalStorage:
    """Writes under MEDIA_ROOT; FastAPI serves it at MEDIA_URL_PREFIX in development."""

    def __init__(self, root: str, url_prefix: str) -> None:
        self.root = Path(root).resolve()
        self.url_prefix = url_prefix.rstrip("/")

    def _path(self, name: str) -> Path:
        path = (self.root / name).resolve()
        if not path.is_relative_to(self.root):  # no "../" escapes
            raise ValueError("invalid storage name")
        return path

    async def put(self, name: str, data: bytes, content_type: str) -> None:
        path = self._path(name)

        def write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        await asyncio.to_thread(write)

    async def get(self, name: str) -> bytes | None:
        path = self._path(name)
        return await asyncio.to_thread(lambda: path.read_bytes() if path.is_file() else None)

    async def exists(self, name: str) -> bool:
        path = self._path(name)
        return await asyncio.to_thread(path.is_file)

    async def delete(self, name: str) -> None:
        path = self._path(name)
        await asyncio.to_thread(lambda: path.unlink(missing_ok=True))

    def url(self, name: str) -> str:
        return f"{self.url_prefix}/{name}"


class S3Storage:
    """Any S3-compatible store (R2, MinIO, Spaces). Requires the optional `boto3` dependency
    (`pip install -e ".[s3]"`). Objects are public-read when S3_PUBLIC_BASE_URL is set; otherwise
    URLs are presigned for 1 hour. Not exercised by the test suite: verify against your provider."""

    def __init__(self, settings: Settings) -> None:
        try:
            import boto3  # type: ignore[import-not-found,import-untyped,unused-ignore]
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError('STORAGE_BACKEND=s3 needs boto3: pip install -e ".[s3]"') from exc
        if not settings.s3_bucket:
            raise RuntimeError("S3_BUCKET is required when STORAGE_BACKEND=s3")
        self.bucket = settings.s3_bucket
        self.public_base = (settings.s3_public_base_url or "").rstrip("/") or None
        self.client: Any = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            region_name=settings.s3_region,
            aws_access_key_id=(
                settings.s3_access_key_id.get_secret_value() if settings.s3_access_key_id else None
            ),
            aws_secret_access_key=(
                settings.s3_secret_access_key.get_secret_value()
                if settings.s3_secret_access_key
                else None
            ),
        )

    async def put(self, name: str, data: bytes, content_type: str) -> None:
        extra = {"ACL": "public-read"} if self.public_base else {}
        await asyncio.to_thread(
            self.client.put_object,
            Bucket=self.bucket,
            Key=name,
            Body=data,
            ContentType=content_type,
            **extra,
        )

    async def get(self, name: str) -> bytes | None:
        def read() -> bytes | None:
            try:
                return bytes(self.client.get_object(Bucket=self.bucket, Key=name)["Body"].read())
            except self.client.exceptions.NoSuchKey:
                return None

        return await asyncio.to_thread(read)

    async def exists(self, name: str) -> bool:
        def head() -> bool:
            try:
                self.client.head_object(Bucket=self.bucket, Key=name)
                return True
            except Exception:
                return False

        return await asyncio.to_thread(head)

    async def delete(self, name: str) -> None:
        await asyncio.to_thread(self.client.delete_object, Bucket=self.bucket, Key=name)

    def url(self, name: str) -> str:
        if self.public_base:
            return f"{self.public_base}/{name}"
        return str(
            self.client.generate_presigned_url(
                "get_object", Params={"Bucket": self.bucket, "Key": name}, ExpiresIn=3600
            )
        )


@lru_cache
def get_storage() -> StorageBackend:
    settings = get_settings()
    if settings.storage_backend == "s3":
        return S3Storage(settings)
    return LocalStorage(settings.media_root, settings.media_url_prefix)


def image_urls(key: str) -> tuple[str, str]:
    storage = get_storage()
    return storage.url(full_name(key)), storage.url(thumb_name(key))
