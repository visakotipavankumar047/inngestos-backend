"""Tests for /api/templates reusing SqliteD1 with real Cloudflare D1 migrations."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.common import get_d1
from app.main import app
from tests.test_imports_api import SqliteD1


def test_template_crud_and_duplicate() -> None:
    fake_d1 = SqliteD1()
    app.dependency_overrides[get_d1] = lambda: fake_d1
    client = TestClient(app)
    try:
        # 1. Create
        r_create = client.post(
            "/api/templates",
            json={
                "name": "DE Subcontractors",
                "mappings": {"Firmenname": "company_name", "E-Mail": "email"},
            },
        )
        assert r_create.status_code == 201
        tpl_id = r_create.json()["id"]
        assert r_create.json()["field_count"] == 2

        # 2. List
        r_list = client.get("/api/templates")
        assert r_list.status_code == 200
        assert len(r_list.json()["templates"]) == 1

        # 3. Update
        r_upd = client.put(
            f"/api/templates/{tpl_id}",
            json={
                "name": "DE Subcontractors v2",
                "mappings": {"Firmenname": "company_name"},
            },
        )
        assert r_upd.status_code == 200
        assert r_upd.json()["name"] == "DE Subcontractors v2"
        assert r_upd.json()["field_count"] == 1

        # 4. Duplicate
        r_dup = client.post(f"/api/templates/{tpl_id}/duplicate")
        assert r_dup.status_code == 201
        assert len(client.get("/api/templates").json()["templates"]) == 2

        # 5. Delete
        r_del = client.delete(f"/api/templates/{tpl_id}")
        assert r_del.status_code == 200
        assert len(client.get("/api/templates").json()["templates"]) == 1
    finally:
        app.dependency_overrides.clear()
