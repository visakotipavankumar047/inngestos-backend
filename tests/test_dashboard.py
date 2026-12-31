"""Tests for /api/dashboard/overview and /api/dashboard/storage using a fake D1."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.api.common import get_d1
from app.main import app


class FakeDashboardD1:
    async def query(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        if "AS total_imports" in sql:
            return [
                {
                    "total_imports": 10,
                    "records_processed": 500,
                    "successful_imports": 9,
                    "failed_imports": 1,
                    "records_needing_review": 12,
                    "avg_processing_ms": 840.4,
                }
            ]
        if "GROUP BY date(created_at)" in sql:
            return [{"label": "2026-12-30", "successful": 3, "failed": 1}]
        if "FROM import_records" in sql:
            return [{"total": 100, "valid_count": 92}]
        if "FROM validation_errors" in sql:
            return [{"missing_required": 3, "duplicate_ids": 2, "format_errors": 3}]
        if "FROM import_jobs j" in sql:
            return [
                {
                    "id": "imp_1",
                    "file_name": "subcontractors.xlsx",
                    "file_type": "xlsx",
                    "total_rows": 120,
                    "status": "completed",
                    "storage_key": "uploads/subcontractors.xlsx",
                    "created_at": "2026-12-30 10:00:00",
                    "schema_name": "Subcontractors",
                    "schema_version": 2,
                }
            ]
        if "FROM audit_logs" in sql:
            return [
                {
                    "id": "evt_1",
                    "action": "user.signup",
                    "entity_type": "user",
                    "entity_id": "u_1",
                    "created_at": "2026-12-30 09:00:00",
                }
            ]
        if "FROM r2_objects" in sql:
            return [{"object_count": 4, "total_bytes": 204800}]
        raise AssertionError(f"Unexpected SQL: {sql}")


def test_dashboard_overview_and_storage() -> None:
    app.dependency_overrides[get_d1] = lambda: FakeDashboardD1()
    client = TestClient(app)
    try:
        r = client.get("/api/dashboard/overview?range=7d")
        assert r.status_code == 200
        body = r.json()
        assert body["range"] == "7d"
        assert body["metrics"]["success_rate"] == 90.0
        assert body["metrics"]["avg_processing_ms"] == 840
        assert body["recent_imports"][0]["target_schema"] == "Subcontractors v2"
        assert body["storage"]["bucket"] == "ingestos-uploads"
        assert body["storage"]["object_count"] == 4

        r_bad = client.get("/api/dashboard/overview?range=1y")
        assert r_bad.status_code == 400

        r_storage = client.get("/api/dashboard/storage")
        assert r_storage.status_code == 200
        assert r_storage.json()["total_bytes"] == 204800
    finally:
        app.dependency_overrides.clear()
