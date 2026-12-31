"""Password hashing (scrypt) and HS256 JWT authentication using PyJWT."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import sys
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from app.worker_context import worker_env

JWT_ALGORITHM = "HS256"
TOKEN_TTL_DAYS = 7


def _derive_password(password: str, salt: bytes) -> bytes:
    if sys.platform == "emscripten":
        from pyodide.ffi import to_js
        from workers import import_from_javascript

        crypto = import_from_javascript("./scrypt.mjs")
        return bytes.fromhex(crypto.derivePassword(to_js(password.encode()), to_js(salt)))

    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def _get_jwt_secret() -> str:
    env = worker_env.get()
    value = getattr(env, "JWT_SECRET_KEY", "") if env is not None else os.getenv("JWT_SECRET_KEY")
    secret = str(value or "").strip()
    if not secret:
        raise RuntimeError(
            "JWT_SECRET_KEY is not set. Add JWT_SECRET_KEY to backend/.env."
        )
    return secret


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = _derive_password(password, salt)
    return f"{base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_b64, digest_b64 = stored_hash.split("$", 1)
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
    except (ValueError, TypeError):
        return False
    actual = _derive_password(password, salt)
    return hmac.compare_digest(actual, expected)


def create_access_token(user_id: str, email: str) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": user_id,
        "email": email,
        "iat": now,
        "exp": now + timedelta(days=TOKEN_TTL_DAYS),
    }
    return jwt.encode(payload, _get_jwt_secret(), algorithm=JWT_ALGORITHM)


def verify_access_token(token: str) -> dict[str, Any] | None:
    try:
        payload = jwt.decode(
            token,
            _get_jwt_secret(),
            algorithms=[JWT_ALGORITHM],
        )
    except jwt.PyJWTError:
        return None
    return payload if isinstance(payload, dict) else None
