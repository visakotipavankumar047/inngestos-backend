"""End-to-end tests for /api/imports backed by real migration SQL in SQLite."""

from __future__ import annotations

import io
import pathlib
import sqlite3
from datetime import datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.api.common import get_d1
from app.main import app

MIGRATIONS_DIR = pathlib.Path(__file__).resolve().parents[1] / "cloudflare" / "migrations"


class SqliteD1:
    """In-memory SQLite executing the real Cloudflare D1 migrations."""

    def __init__(self) -> None:
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        for mig in sorted(MIGRATIONS_DIR.glob("*.sql")):
            self.conn.executescript(mig.read_text(encoding="utf-8"))

    async def query(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        cur = self.conn.execute(sql, params or [])
        self.conn.commit()
        if cur.description is None:
            return []
        return [dict(row) for row in cur.fetchall()]

    async def query_batch(self, statements: list[tuple[str, list[Any] | None]]) -> None:
        with self.conn:
            for sql, params in statements:
                self.conn.execute(sql, params or [])


@pytest.fixture
def import_client():
    database = SqliteD1()
    app.dependency_overrides[get_d1] = lambda: database
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_d1, None)


def test_full_import_lifecycle() -> None:
    fake_d1 = SqliteD1()
    app.dependency_overrides[get_d1] = lambda: fake_d1
    client = TestClient(app)
    try:
        # 1. Empty list on fresh DB
        r_empty = client.get("/api/imports")
        assert r_empty.status_code == 200
        assert r_empty.json()["imports"] == []

        # 2. Upload CSV with German headers & one invalid row
        csv_bytes = (
            b"Firmenname,Ansprechpartner,E-Mail,Mitarbeiteranzahl\n"
            b"Bauer Tiefbau GmbH,Jonas Weber,j.weber@bauertiefbau.de,42\n"
            b"Broken Co,Anna Klein,not-an-email,abc\n"
        )
        r_up = client.post(
            "/api/imports/upload",
            files={"file": ("subcontractors.csv", csv_bytes, "text/csv")},
            data={"import_mode": "upsert"},
        )
        assert r_up.status_code == 201
        job_id = r_up.json()["id"]
        assert r_up.json()["total_rows"] == 2

        # 3. Validate job persists valid/invalid counts & errors
        r_val = client.post(f"/api/imports/{job_id}/validate")
        assert r_val.status_code == 200
        assert r_val.json()["valid_rows"] == 1
        assert r_val.json()["failed_rows"] == 1

        # 4. Commit blocked when exclude_invalid=False
        r_block = client.post(f"/api/imports/{job_id}/commit", json={"exclude_invalid": False})
        assert r_block.status_code == 409

        # 5. Commit excluding invalid rows succeeds (partial)
        r_commit = client.post(f"/api/imports/{job_id}/commit", json={"exclude_invalid": True})
        assert r_commit.status_code == 200
        assert r_commit.json()["status"] == "partial"
        assert r_commit.json()["inserted_records"] == 1
        assert r_commit.json()["skipped_records"] == 1

        # 6. List & detail reflect persisted job
        r_list = client.get("/api/imports")
        assert len(r_list.json()["imports"]) == 1
        assert r_list.json()["imports"][0]["id"] == job_id

        r_detail = client.get(f"/api/imports/{job_id}")
        assert r_detail.status_code == 200
        assert r_detail.json()["job"]["status"] == "partial"
        assert len(r_detail.json()["errors"]) == 2

        # 7. Error report CSV download
        r_csv = client.get(f"/api/imports/{job_id}/errors/export")
        assert r_csv.status_code == 200
        assert "INVALID_EMAIL" in r_csv.text
        assert "INVALID_NUMBER" in r_csv.text
    finally:
        app.dependency_overrides.clear()


def test_full_file_is_validated_and_commit_is_repeatable(import_client: TestClient) -> None:
    client = import_client
    data = "Firmenname,Ansprechpartner,E-Mail\n" + "".join(
        f"Company {row},Contact,person{row}@example.org\n" for row in range(201)
    ) + "Invalid,Contact,bad-email\n"
    upload = client.post("/api/imports/upload", files={"file": ("large.csv", data)})
    assert upload.status_code == 201, upload.text
    job_url = f"/api/imports/{upload.json()['id']}"
    assert client.post(f"{job_url}/commit", json={}).status_code == 409

    validated = client.post(f"{job_url}/validate").json()
    assert (validated["valid_rows"], validated["failed_rows"]) == (201, 1)
    assert "202,email,INVALID_EMAIL" in client.get(f"{job_url}/errors/export").text

    # Reconfirm mappings after validation so stale results cannot be committed.
    assert client.post(f"{job_url}/mappings", json={"mappings": {"E-Mail": "email"}}).status_code == 200
    assert client.post(f"{job_url}/commit", json={}).status_code == 409
    assert client.post(f"{job_url}/validate").status_code == 200

    committed = client.post(f"{job_url}/commit", json={}).json()
    assert committed["inserted_records"] == 201
    assert committed["skipped_records"] == 1
    assert client.post(f"{job_url}/commit", json={}).json() == committed
    assert client.post(f"{job_url}/validate").status_code == 409
    assert client.post(f"{job_url}/mappings", json={"mappings": {}}).status_code == 409
    records = client.get("/api/records", params={"search": "person200@example.org"}).json()["records"]
    assert records[0]["data"]["company_name"] == "Company 200"


def test_import_modes_and_native_excel_dates(import_client: TestClient) -> None:
    client = import_client

    def upload_and_commit(mode: str, file: tuple[str, bytes | str]) -> dict[str, Any]:
        upload = client.post("/api/imports/upload", data={"import_mode": mode}, files={"file": file})
        assert upload.status_code == 201, upload.text
        job_url = f"/api/imports/{upload.json()['id']}"
        assert client.post(f"{job_url}/validate").json()["failed_rows"] == 0
        return client.post(f"{job_url}/commit", json={}).json()

    workbook = Workbook()
    workbook.active.append(["Firmenname", "Ansprechpartner", "E-Mail", "Zertifikat_Ablauf"])
    workbook.active.append(["Original", "Contact", "existing@example.org", datetime(2028, 4, 3)])
    file = io.BytesIO()
    workbook.save(file)
    assert upload_and_commit("upsert", ("source.xlsx", file.getvalue()))["inserted_records"] == 1

    header = "Firmenname;Ansprechpartner;E-Mail\n"
    changes = "Updated;Contact;existing@example.org\nNew;Contact;new@example.org\n"
    inserted = upload_and_commit("insert", ("new.csv", header + changes))
    assert (inserted["inserted_records"], inserted["updated_records"], inserted["skipped_records"]) == (1, 0, 1)
    existing = client.get("/api/records", params={"search": "existing@example.org"}).json()["records"][0]
    assert existing["data"]["company_name"] == "Original"
    assert existing["data"]["certification_expiry"] == "2028-04-03"

    updated = upload_and_commit("update", ("updates.csv", header + changes.replace("new@", "missing@")))
    assert (updated["inserted_records"], updated["updated_records"], updated["skipped_records"]) == (0, 1, 1)
    records = {r["external_id"]: r["data"]["company_name"] for r in client.get("/api/records").json()["records"]}
    assert records == {"existing@example.org": "Updated", "new@example.org": "New"}
