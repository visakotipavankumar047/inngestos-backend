"""Tests for /api/schemas reusing SqliteD1 with real Cloudflare D1 migrations."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.common import get_d1
from app.main import app
from tests.test_imports_api import SqliteD1


def test_schema_crud_duplicate_and_versioning() -> None:
    fake_d1 = SqliteD1()
    app.dependency_overrides[get_d1] = lambda: fake_d1
    client = TestClient(app)
    try:
        # 1. Create schema
        r_create = client.post(
            "/api/schemas",
            json={"name": "Vendors", "description": "External vendor directory"},
        )
        assert r_create.status_code == 201
        schema_id = r_create.json()["id"]
        assert r_create.json()["version"] == 1
        assert len(r_create.json()["fields"]) == 1

        # 2. List schemas
        r_list = client.get("/api/schemas")
        assert r_list.status_code == 200
        assert len(r_list.json()["schemas"]) == 1

        # 3. Publish v2 with 2 fields
        r_v2 = client.post(
            f"/api/schemas/{schema_id}/versions",
            json={
                "fields": [
                    {"field_name": "external_id", "data_type": "string", "is_unique": True},
                    {"field_name": "email", "data_type": "email", "is_required": True, "aliases": ["E-Mail"]},
                ]
            },
        )
        assert r_v2.status_code == 201
        assert r_v2.json()["version"] == 2
        assert len(r_v2.json()["fields"]) == 2
        assert len(r_v2.json()["versions"]) == 2

        # 4. Duplicate schema
        r_dup = client.post(f"/api/schemas/{schema_id}/duplicate")
        assert r_dup.status_code == 201
        assert r_dup.json()["version"] == 1
        assert len(r_dup.json()["fields"]) == 2
        assert len(client.get("/api/schemas").json()["schemas"]) == 2
    finally:
        app.dependency_overrides.clear()
