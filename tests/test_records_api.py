"""Tests for /api/records reusing SqliteD1 with real Cloudflare D1 migrations."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.common import get_d1
from app.main import app
from tests.test_imports_api import SqliteD1


def test_records_crud_and_bulk_delete() -> None:
    fake_d1 = SqliteD1()
    app.dependency_overrides[get_d1] = lambda: fake_d1
    client = TestClient(app)
    try:
        # 1. Create record
        r_create = client.post(
            "/api/records",
            json={
                "external_id": "SUB-104",
                "data": {"company_name": "Bauer GmbH", "email": "j.weber@bauer.de"},
            },
        )
        assert r_create.status_code == 201
        rid = r_create.json()["id"]
        assert r_create.json()["external_id"] == "SUB-104"

        # 2. List + search
        r_list = client.get("/api/records?search=bauer")
        assert r_list.status_code == 200
        assert len(r_list.json()["records"]) == 1

        # 3. Update
        r_upd = client.put(
            f"/api/records/{rid}",
            json={"data": {"company_name": "Bauer Tiefbau GmbH", "email": "j.weber@bauer.de"}},
        )
        assert r_upd.status_code == 200
        assert r_upd.json()["data"]["company_name"] == "Bauer Tiefbau GmbH"

        # 4. Bulk delete
        r_del = client.post("/api/records/bulk-delete", json={"ids": [rid]})
        assert r_del.status_code == 200
        assert r_del.json()["deleted"] == 1
        assert client.get("/api/records").json()["records"] == []
    finally:
        app.dependency_overrides.clear()
