"""Object storage with signed, expiring access links.

Local disk is the default; S3-compatible storage is supported through the same
interface when ``STORAGE_BACKEND=s3`` (requires the optional ``boto3`` extra).
Stored objects are private: reading always requires a signed token.
"""

from __future__ import annotations

import hashlib
import hmac
import time
import uuid
from pathlib import Path

import jwt

from app.core.config import settings
from app.core.errors import NotFound

ALLOWED_MIME = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "application/msword",
    "application/vnd.ms-powerpoint",
    "text/plain",
    "image/png",
    "image/jpeg",
    "image/webp",
    "image/svg+xml",
    "audio/mpeg",
    "audio/wav",
    "audio/ogg",
    "audio/webm",
    "text/vtt",
    "application/json",
}

# EICAR test string is the only "malware" we can detect without ClamAV; the
# interface is real, the signature list is intentionally minimal and documented.
EICAR = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


class StorageError(Exception):
    pass


class LocalStorage:
    backend = "local"

    def __init__(self, root: str | None = None) -> None:
        self.root = Path(root or settings.storage_local_root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        safe = Path(key)
        if safe.is_absolute() or ".." in safe.parts:
            raise StorageError("invalid storage key")
        return self.root / safe

    def save(self, data: bytes, *, key: str | None = None, content_type: str) -> str:
        if content_type not in ALLOWED_MIME:
            raise StorageError(f"content type not allowed: {content_type}")
        if len(data) > settings.upload_max_bytes:
            raise StorageError("file exceeds the configured maximum size")
        key = key or f"{uuid.uuid4().hex}{_ext_for(content_type)}"
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return key

    def read(self, key: str) -> bytes:
        path = self._path(key)
        if not path.exists():
            raise NotFound("File not found")
        return path.read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).exists()

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.exists():
            path.unlink()


class S3Storage:
    backend = "s3"

    def __init__(self) -> None:
        try:
            import boto3  # type: ignore
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise StorageError(
                "STORAGE_BACKEND=s3 requires the optional dependency: pip install 'athena-api[s3]'"
            ) from exc
        self.client = boto3.client(
            "s3",
            region_name=settings.s3_region,
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
        )
        self.bucket = settings.s3_bucket
        if not self.bucket:
            raise StorageError("S3_BUCKET must be set when STORAGE_BACKEND=s3")

    def save(self, data: bytes, *, key: str | None = None, content_type: str) -> str:
        if content_type not in ALLOWED_MIME:
            raise StorageError(f"content type not allowed: {content_type}")
        key = key or f"{uuid.uuid4().hex}{_ext_for(content_type)}"
        self.client.put_object(
            Bucket=self.bucket, Key=key, Body=data, ContentType=content_type, ServerSideEncryption="AES256"
        )
        return key

    def read(self, key: str) -> bytes:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        except Exception as exc:  # noqa: BLE001
            raise NotFound("File not found") from exc

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:  # noqa: BLE001
            return False

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


def _ext_for(content_type: str) -> str:
    return {
        "application/pdf": ".pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
        "text/plain": ".txt",
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/webp": ".webp",
        "image/svg+xml": ".svg",
        "audio/mpeg": ".mp3",
        "audio/wav": ".wav",
        "audio/ogg": ".ogg",
        "text/vtt": ".vtt",
        "application/json": ".json",
    }.get(content_type, ".bin")


_storage = None


def get_storage():
    global _storage
    if _storage is None:
        _storage = S3Storage() if settings.storage_backend == "s3" else LocalStorage()
    return _storage


def scan_for_malware(data: bytes, filename: str) -> list[str]:
    """Cheap, deterministic checks. A production deployment plugs ClamAV here."""
    findings: list[str] = []
    if EICAR in data:
        findings.append("eicar_test_signature")
    if b"MZ" == data[:2] and filename.lower().endswith((".pdf", ".docx", ".pptx", ".txt", ".png", ".jpg")):
        findings.append("executable_masquerading_as_document")
    if b"<script" in data[:4096].lower():
        findings.append("inline_script_in_upload")
    return findings


def sign_key(key: str, *, ttl_seconds: int = 3600) -> str:
    payload = {"k": key, "exp": int(time.time()) + ttl_seconds}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def verify_signed_key(token: str) -> str:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise NotFound("Asset link is invalid or has expired") from exc
    return payload["k"]


def asset_url(key: str | None, *, ttl_seconds: int = 3600) -> str | None:
    if not key:
        return None
    return f"{settings.public_api_url}{settings.api_prefix}/assets/{sign_key(key, ttl_seconds=ttl_seconds)}"


def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hmac_sign(secret: str, payload: str) -> str:
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
