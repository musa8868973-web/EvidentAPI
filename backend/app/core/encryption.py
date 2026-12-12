"""AES-256-GCM encryption with key versioning, rotation, and AAD binding (README 13.4)."""

from __future__ import annotations

import base64
import json
import os
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import Settings, get_settings
from app.core.exceptions import EncryptionError

_ENVELOPE_VERSION = 1
_NONCE_SIZE = 12
_KEY_SIZE = 32
_MIN_TAG_SIZE = 16
_MAX_KEY_ID_BYTES = 64


def decode_aes256_key(encoded_key: str) -> bytes:
    """Decode a base64-encoded 256-bit (32-byte) AES key."""
    cleaned = encoded_key.strip()
    if not cleaned:
        raise EncryptionError("Encryption key must not be empty.")
    try:
        # Support both standard base64 and urlsafe base64.
        raw = base64.urlsafe_b64decode(cleaned.encode("ascii"))
    except Exception as exc:
        raise EncryptionError("Encryption key is not valid base64.") from exc
    if len(raw) != _KEY_SIZE:
        raise EncryptionError(f"Encryption key must decode to exactly {_KEY_SIZE} bytes.")
    return raw


def parse_previous_keys(raw_value: str) -> dict[str, bytes]:
    """Parse ``key_id:base64_key,...`` into a validated key dictionary."""
    keys: dict[str, bytes] = {}
    cleaned = raw_value.strip()
    if not cleaned:
        return keys
    for entry in cleaned.split(","):
        item = entry.strip()
        if not item:
            continue
        if ":" not in item:
            raise EncryptionError("Previous encryption key entry must have 'key_id:key' format.")
        key_id, encoded = item.split(":", 1)
        key_id = key_id.strip()
        if not key_id or len(key_id.encode("utf-8")) > _MAX_KEY_ID_BYTES:
            raise EncryptionError("Invalid encryption key identifier.")
        if key_id in keys:
            raise EncryptionError("Duplicate previous encryption key identifier.")
        keys[key_id] = decode_aes256_key(encoded)
    return keys


class KeyRing:
    """Manages an active AES-256-GCM key and optional retired keys for rotation."""

    def __init__(
        self,
        *,
        active_key_id: str,
        active_key: bytes,
        previous_keys: dict[str, bytes] | None = None,
    ) -> None:
        key_id_bytes = active_key_id.encode("utf-8")
        if not key_id_bytes or len(key_id_bytes) > _MAX_KEY_ID_BYTES:
            raise EncryptionError("Active key_id must be 1..64 UTF-8 bytes.")
        if len(active_key) != _KEY_SIZE:
            raise EncryptionError("Active encryption key must be 32 bytes.")

        self.active_key_id = active_key_id
        self._keys: dict[str, bytes] = {}
        if previous_keys:
            for old_id, old_key in previous_keys.items():
                if old_id == active_key_id:
                    raise EncryptionError("Previous keys must not reuse the active key_id.")
                if len(old_key) != _KEY_SIZE:
                    raise EncryptionError("All encryption keys must be 32 bytes.")
                self._keys[old_id] = old_key
        self._keys[active_key_id] = active_key

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> KeyRing:
        cfg = settings or get_settings()
        active_key = decode_aes256_key(cfg.encryption_key.get_secret_value())
        prev = parse_previous_keys(cfg.encryption_previous_keys.get_secret_value())
        return cls(
            active_key_id=cfg.encryption_key_id,
            active_key=active_key,
            previous_keys=prev,
        )

    def encrypt(self, plaintext: bytes, *, associated_data: bytes) -> bytes:
        """Encrypt ``plaintext`` with the active key and bind ``associated_data``."""
        if not associated_data:
            raise EncryptionError("Associated authenticated data must be non-empty.")
        key_id_bytes = self.active_key_id.encode("utf-8")
        nonce = os.urandom(_NONCE_SIZE)
        aesgcm = AESGCM(self._keys[self.active_key_id])
        ciphertext = aesgcm.encrypt(nonce, plaintext, associated_data)
        return (
            bytes([_ENVELOPE_VERSION, len(key_id_bytes)])
            + key_id_bytes
            + nonce
            + ciphertext
        )

    def decrypt(self, envelope: bytes, *, associated_data: bytes) -> bytes:
        """Decrypt and authenticate ``envelope`` with embedded key_id and ``associated_data``."""
        if not associated_data:
            raise EncryptionError("Associated authenticated data must be non-empty.")
        key_id, nonce, ciphertext = self._unpack(envelope)
        key = self._keys.get(key_id)
        if key is None:
            raise EncryptionError("Unknown encryption key identifier.")
        aesgcm = AESGCM(key)
        try:
            return aesgcm.decrypt(nonce, ciphertext, associated_data)
        except InvalidTag as exc:
            raise EncryptionError("Decryption failed: ciphertext or AAD is invalid.") from exc

    def needs_rotation(self, envelope: bytes) -> bool:
        """Return True if ``envelope`` was encrypted with a non-active key_id."""
        key_id, _, _ = self._unpack(envelope)
        return key_id != self.active_key_id

    def rotate(self, envelope: bytes, *, associated_data: bytes) -> bytes:
        """Decrypt with the embedded key and re-encrypt with the active key."""
        plaintext = self.decrypt(envelope, associated_data=associated_data)
        return self.encrypt(plaintext, associated_data=associated_data)

    def encrypt_json(self, payload: dict[str, Any], *, associated_data: bytes) -> bytes:
        """Serialize JSON deterministically and encrypt it."""
        raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        return self.encrypt(raw, associated_data=associated_data)

    def decrypt_json(self, envelope: bytes, *, associated_data: bytes) -> dict[str, Any]:
        """Decrypt and deserialize a JSON object."""
        raw = self.decrypt(envelope, associated_data=associated_data)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise EncryptionError("Decrypted payload is not valid JSON.") from exc
        if not isinstance(data, dict):
            raise EncryptionError("Decrypted JSON payload must be an object.")
        return data

    @staticmethod
    def _unpack(envelope: bytes) -> tuple[str, bytes, bytes]:
        if len(envelope) < 2 + _NONCE_SIZE + _MIN_TAG_SIZE:
            raise EncryptionError("Invalid ciphertext envelope.")
        version = envelope[0]
        if version != _ENVELOPE_VERSION:
            raise EncryptionError("Unsupported ciphertext envelope version.")
        key_id_len = envelope[1]
        header_end = 2 + key_id_len
        min_len = header_end + _NONCE_SIZE + _MIN_TAG_SIZE
        if key_id_len == 0 or key_id_len > _MAX_KEY_ID_BYTES or len(envelope) < min_len:
            raise EncryptionError("Invalid ciphertext header.")
        try:
            key_id = envelope[2:header_end].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise EncryptionError("Invalid key identifier encoding.") from exc
        nonce = envelope[header_end : header_end + _NONCE_SIZE]
        ciphertext = envelope[header_end + _NONCE_SIZE :]
        return key_id, nonce, ciphertext
