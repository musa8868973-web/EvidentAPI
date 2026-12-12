"""AES-256-GCM encryption, AAD binding, tampering, and key rotation tests (Module 1.4)."""

from __future__ import annotations

import base64
import os

import pytest

from app.core.encryption import KeyRing, decode_aes256_key, parse_previous_keys
from app.core.exceptions import EncryptionError


def _gen_key_b64() -> str:
    return base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")


def test_decode_aes256_key_rejects_invalid_keys() -> None:
    with pytest.raises(EncryptionError):
        decode_aes256_key("")
    with pytest.raises(EncryptionError):
        decode_aes256_key("not-valid-base64!!!")
    with pytest.raises(EncryptionError):
        decode_aes256_key(base64.urlsafe_b64encode(b"short-16-bytes!!").decode("ascii"))


def test_parse_previous_keys_validates_format_and_duplicates() -> None:
    k1 = _gen_key_b64()
    k2 = _gen_key_b64()
    parsed = parse_previous_keys(f"v1:{k1}, v2:{k2}")
    assert set(parsed.keys()) == {"v1", "v2"}

    with pytest.raises(EncryptionError):
        parse_previous_keys("missing-colon")
    with pytest.raises(EncryptionError):
        parse_previous_keys(f"v1:{k1},v1:{k2}")


def test_encrypt_decrypt_json_and_aad_binding() -> None:
    ring = KeyRing(active_key_id="v1", active_key=os.urandom(32))
    aad = b"monitor:11111111-1111-1111-1111-111111111111:request_config"
    payload = {"headers": {"Authorization": "Bearer super-secret-token"}}

    blob = ring.encrypt_json(payload, associated_data=aad)
    assert b"super-secret-token" not in blob
    assert ring.decrypt_json(blob, associated_data=aad) == payload

    # Transplanting ciphertext to another record (different AAD) must fail
    wrong_aad = b"monitor:22222222-2222-2222-2222-222222222222:request_config"
    with pytest.raises(EncryptionError):
        ring.decrypt_json(blob, associated_data=wrong_aad)

    # Empty AAD is rejected
    with pytest.raises(EncryptionError):
        ring.encrypt(b"secret", associated_data=b"")


def test_tampered_ciphertext_or_header_is_rejected() -> None:
    ring = KeyRing(active_key_id="v1", active_key=os.urandom(32))
    aad = b"monitor:abc:request_config"
    blob = bytearray(ring.encrypt(b"sensitive-value", associated_data=aad))

    # Flip a byte in the ciphertext/tag tail
    tampered_tail = bytearray(blob)
    tampered_tail[-1] ^= 0xFF
    with pytest.raises(EncryptionError):
        ring.decrypt(bytes(tampered_tail), associated_data=aad)

    # Corrupt version byte
    tampered_ver = bytearray(blob)
    tampered_ver[0] = 99
    with pytest.raises(EncryptionError):
        ring.decrypt(bytes(tampered_ver), associated_data=aad)

    # Truncated envelope
    with pytest.raises(EncryptionError):
        ring.decrypt(bytes(blob[:10]), associated_data=aad)


def test_key_rotation_decrypts_old_key_and_reencrypts_with_active_key() -> None:
    key_v1 = os.urandom(32)
    key_v2 = os.urandom(32)
    aad = b"monitor:123:request_config"

    ring_v1 = KeyRing(active_key_id="v1", active_key=key_v1)
    ct_v1 = ring_v1.encrypt(b"api-key-secret", associated_data=aad)

    ring_v2 = KeyRing(active_key_id="v2", active_key=key_v2, previous_keys={"v1": key_v1})
    assert ring_v2.needs_rotation(ct_v1) is True
    assert ring_v2.decrypt(ct_v1, associated_data=aad) == b"api-key-secret"

    ct_v2 = ring_v2.rotate(ct_v1, associated_data=aad)
    assert ring_v2.needs_rotation(ct_v2) is False
    assert ring_v2.decrypt(ct_v2, associated_data=aad) == b"api-key-secret"

    # Once v1 is retired completely, ct_v1 fails while ct_v2 succeeds
    ring_v2_only = KeyRing(active_key_id="v2", active_key=key_v2)
    with pytest.raises(EncryptionError):
        ring_v2_only.decrypt(ct_v1, associated_data=aad)
    assert ring_v2_only.decrypt(ct_v2, associated_data=aad) == b"api-key-secret"
