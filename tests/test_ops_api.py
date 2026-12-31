"""Tests for /api/analytics, /api/activity, and /api/settings/status."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.common import get_d1
from app.main import app
from tests.test_imports_api import SqliteD1


def test_analytics_activity_and_settings() -> None:
    fake_d1 = SqliteD1()
    app.dependency_overrides[get_d1] = lambda: fake_d1
    client = TestClient(app)
    try:
        # Upload one file so analytics & activity have real rows
        csv_bytes = (
            b"Firmenname,Ansprechpartner,E-Mail\n"
            b"Bauer GmbH,Jonas Weber,j.weber@bauer.de\n"
        )
        r_up = client.post(
            "/api/imports/upload",
            files={"file": ("sub.csv", csv_bytes, "text/csv")},
        )
        assert r_up.status_code == 201

        r_ana = client.get("/api/analytics?range=30d")
        assert r_ana.status_code == 200
        body = r_ana.json()
        assert body["metrics"]["total_imports"] == 1
        assert body["by_file_type"][0]["label"] == "CSV"

        r_act = client.get("/api/activity?entity_type=import")
        assert r_act.status_code == 200
        assert len(r_act.json()["events"]) == 1
        assert r_act.json()["events"][0]["action"] == "file.uploaded"

        r_set = client.get("/api/settings/status")
        assert r_set.status_code == 200
        assert r_set.json()["fastapi"]["connected"] is True
        assert r_set.json()["d1"]["database_name"] == "ingestos-db"
        assert r_set.json()["r2"]["bucket"] == "ingestos-uploads"
    finally:
        app.dependency_overrides.clear()
