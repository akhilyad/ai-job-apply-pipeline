"""Argon2 password hashing, JWT auth tokens, and AES-256-GCM credential vault."""

from __future__ import annotations

import base64
import hashlib
import os
from datetime import datetime, timedelta, timezone
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from app.core.config import get_settings

_ph = PasswordHasher()


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def create_access_token(user_id: str, tenant_id: str, email: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "tenant_id": tenant_id,
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def _derive_aes_key(master_key: str) -> bytes:
    """Derive a deterministic 256-bit AES key from VAULT_MASTER_KEY."""
    return hashlib.sha256(master_key.encode("utf-8")).digest()


def encrypt_secret(plaintext: str, aad: str = "") -> str:
    """Encrypt secret string with AES-256-GCM and tenant-scoped AAD."""
    settings = get_settings()
    key = _derive_aes_key(settings.vault_master_key)
    nonce = os.urandom(12)
    aesgcm = AESGCM(key)
    ct = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), aad.encode("utf-8") if aad else None)
    return "v1:" + base64.b64encode(nonce + ct).decode("ascii")


def decrypt_secret(token: str, aad: str = "") -> str:
    """Decrypt AES-256-GCM token using tenant-scoped AAD."""
    if not token.startswith("v1:"):
        raise ValueError("Unsupported encrypted secret format")
    settings = get_settings()
    key = _derive_aes_key(settings.vault_master_key)
    raw = base64.b64decode(token[3:])
    nonce, ct = raw[:12], raw[12:]
    aesgcm = AESGCM(key)
    pt = aesgcm.decrypt(nonce, ct, aad.encode("utf-8") if aad else None)
    return pt.decode("utf-8")
