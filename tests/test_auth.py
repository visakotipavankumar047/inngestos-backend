"""Tests for /api/auth/signup, /api/auth/signin, and /api/auth/me using a fake D1."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.api.common import get_d1
from app.api.security import hash_password, verify_password
from app.main import app


class FakeD1:
    def __init__(self) -> None:
        self.users: dict[str, dict[str, Any]] = {}
        self.audits: list[dict[str, Any]] = []

    async def query(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        params = params or []
        if sql.startswith("SELECT id, name, email, password_hash FROM users"):
            email = params[0]
            return [u for u in self.users.values() if u["email"] == email]
        if sql.startswith("INSERT INTO users"):
            uid, name, email, pw_hash = params
            self.users[uid] = {"id": uid, "name": name, "email": email, "password_hash": pw_hash}
            return []
        if sql.startswith("INSERT INTO audit_logs"):
            self.audits.append({"id": params[0], "action": params[1], "entity_id": params[3]})
            return []
        if sql.startswith("SELECT id, name, email FROM users WHERE id"):
            uid = params[0]
            u = self.users.get(uid)
            return [{"id": u["id"], "name": u["name"], "email": u["email"]}] if u else []
        raise AssertionError(f"Unexpected SQL: {sql}")


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("secret-pass-123")
    assert verify_password("secret-pass-123", hashed)
    assert not verify_password("wrong-pass", hashed)


def test_signup_duplicate_signin_and_me(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JWT_SECRET_KEY", "test-jwt-secret-key-for-pytest-only-32bytes")
    fake_d1 = FakeD1()
    app.dependency_overrides[get_d1] = lambda: fake_d1
    client = TestClient(app)
    try:
        r1 = client.post(
            "/api/auth/signup",
            json={"name": "Ada Lovelace", "email": "ADA@EXAMPLE.COM", "password": "password123"},
        )
        assert r1.status_code == 201
        data = r1.json()
        assert data["user"]["email"] == "ada@example.com"
        assert data["access_token"].count(".") == 2
        assert len(fake_d1.audits) == 1

        # Duplicate email rejected
        r_dup = client.post(
            "/api/auth/signup",
            json={"name": "Ada Clone", "email": "ada@example.com", "password": "password123"},
        )
        assert r_dup.status_code == 409

        # Wrong password rejected
        r_bad = client.post(
            "/api/auth/signin",
            json={"email": "ada@example.com", "password": "wrongpassword"},
        )
        assert r_bad.status_code == 401

        # Valid sign-in succeeds
        r_ok = client.post(
            "/api/auth/signin",
            json={"email": "ada@example.com", "password": "password123"},
        )
        assert r_ok.status_code == 200
        token = r_ok.json()["access_token"]

        # /me returns the signed-in user
        r_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r_me.status_code == 200
        assert r_me.json()["name"] == "Ada Lovelace"

        # Tampered JWT rejected
        r_tampered = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}x"})
        assert r_tampered.status_code == 401
    finally:
        app.dependency_overrides.clear()
