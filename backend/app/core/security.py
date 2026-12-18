"""Argon2id password hashing, opaque session tokens, CSRF tokens, and Origin checks."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from functools import lru_cache
from typing import Any
from urllib.parse import urlparse

PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128


@lru_cache(maxsize=1)
def _get_password_hasher() -> Any:
    from argon2 import PasswordHasher

    return PasswordHasher()


@lru_cache(maxsize=1)
def _dummy_password_hash() -> str:
    """Pre-computed Argon2id hash used for constant-time unknown-email verification."""
    return _get_password_hasher().hash("evidentapi-dummy-password-for-timing-parity")


def validate_password_policy(password: str) -> None:
    """Enforce the 12-128 character password policy."""
    if len(password) < PASSWORD_MIN_LENGTH or len(password) > PASSWORD_MAX_LENGTH:
        raise ValueError(
            f"Password must be between {PASSWORD_MIN_LENGTH} and {PASSWORD_MAX_LENGTH} characters."
        )
    if not password.strip():
        raise ValueError("Password must not be whitespace only.")


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    validate_password_policy(password)
    return _get_password_hasher().hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

    try:
        return _get_password_hasher().verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def verify_dummy_password(password: str) -> None:
    """Run Argon2id verification against a dummy hash to mitigate user enumeration timing."""
    verify_password(password, _dummy_password_hash())


def generate_session_token() -> str:
    """Generate a 256-bit cryptographically random opaque session token."""
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> bytes:
    """Return the 32-byte SHA-256 digest of a raw session token."""
    return hashlib.sha256(token.encode("utf-8")).digest()


def _csrf_signature(secret_key: str, session_id: uuid.UUID, nonce: str) -> str:
    message = f"{session_id}:{nonce}".encode()
    return hmac.new(secret_key.encode("utf-8"), message, hashlib.sha256).hexdigest()


def create_csrf_token(secret_key: str, session_id: uuid.UUID) -> str:
    """Create a session-bound HMAC-SHA256 signed CSRF token (`<nonce>.<signature>`)."""
    nonce = secrets.token_urlsafe(24)
    signature = _csrf_signature(secret_key, session_id, nonce)
    return f"{nonce}.{signature}"


def verify_csrf_token(
    *,
    secret_key: str,
    session_id: uuid.UUID,
    cookie_token: str | None,
    header_token: str | None,
) -> bool:
    """Verify double-submit CSRF tokens and bind them cryptographically to ``session_id``."""
    if not cookie_token or not header_token:
        return False
    if not hmac.compare_digest(cookie_token, header_token):
        return False
    parts = header_token.split(".", 1)
    if len(parts) != 2:
        return False
    nonce, provided_sig = parts
    if not nonce or not provided_sig:
        return False
    expected_sig = _csrf_signature(secret_key, session_id, nonce)
    return hmac.compare_digest(provided_sig, expected_sig)


def extract_origin(url: str) -> str | None:
    """Return normalized `scheme://netloc` for an Origin or URL, or None if invalid."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc or "*" in parsed.netloc:
        return None
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def _normalize_configured_origin(raw: str) -> str | None:
    cleaned = raw.strip().rstrip("/")
    if not cleaned:
        return None
    if "://" not in cleaned:
        scheme = (
            "http"
            if cleaned.startswith(("localhost", "127.0.0.1", "[::1]"))
            else "https"
        )
        cleaned = f"{scheme}://{cleaned}"
    return extract_origin(cleaned)


def build_allowed_origins(
    *,
    frontend_url: str,
    additional_cors_origins: str = "",
    vercel_url: str = "",
    vercel_branch_url: str = "",
    vercel_production_url: str = "",
) -> list[str]:
    """Build deduplicated, validated allowed origins for CORS and Origin checks."""
    candidates: list[str] = [
        frontend_url,
        *additional_cors_origins.split(","),
        vercel_production_url,
        vercel_branch_url,
        vercel_url,
    ]
    origins: list[str] = []
    for item in candidates:
        normalized = _normalize_configured_origin(item)
        if normalized is not None and normalized not in origins:
            origins.append(normalized)
    return origins


def is_valid_request_origin(
    *,
    origin_header: str | None,
    referer_header: str | None,
    allowed_frontend_url: str,
    allowed_origins: list[str] | tuple[str, ...] | None = None,
) -> bool:
    """Strictly validate request Origin (or Referer origin if Origin is absent)."""
    candidates = allowed_origins if allowed_origins is not None else [allowed_frontend_url]
    expected_origins = [
        normalized
        for item in candidates
        if (normalized := _normalize_configured_origin(item)) is not None
    ]
    if not expected_origins:
        return False

    raw = origin_header if origin_header is not None else referer_header
    if raw is None:
        return False
    actual = extract_origin(raw)
    if actual is None:
        return False
    return any(hmac.compare_digest(actual, expected) for expected in expected_origins)
