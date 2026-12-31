"""Unit tests for wrangler.jsonc-backed remote Cloudflare D1/R2 connectors."""

import asyncio
import json
import sqlite3
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.connectors import (
    CloudflareConfig,
    ConnectorConfigError,
    D1Client,
    D1Error,
    get_cloudflare_config,
)
from app.connectors.d1 import _interpolate_sql
from app.main import app


def test_wrangler_query_keeps_question_marks_inside_values() -> None:
    sql = _interpolate_sql("SELECT ?, ?;", ["Which company's data?", "second field"])
    with sqlite3.connect(":memory:") as connection:
        assert connection.execute(sql).fetchone() == ("Which company's data?", "second field")


def test_reads_wrangler_jsonc_without_env_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CLOUDFLARE_D1_DATABASE_ID", raising=False)

    cfg = get_cloudflare_config()
    assert cfg.d1_database_name == "ingestos-db"
    assert cfg.d1_database_id == "54f33dd6-28f7-44c7-8399-db5237d1e7d0"
    assert cfg.r2_bucket == "ingestos-uploads"
    assert cfg.d1_mode == "wrangler-cli"


def test_missing_wrangler_file_raises_clear_error(tmp_path: Path) -> None:
    with pytest.raises(ConnectorConfigError, match="Wrangler config not found"):
        get_cloudflare_config(wrangler_path=tmp_path / "missing.jsonc")


def test_docker_without_d1_token_reports_configuration_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CLOUDFLARE_D1_REQUIRE_HTTP", "1")
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)

    assert get_cloudflare_config().account_id
    with TestClient(app) as client:
        sign_in = client.post(
            "/api/auth/signin",
            json={"email": "reviewer@example.invalid", "password": "not-used"},
        )
        for response in (sign_in, client.get("/db/health")):
            assert response.status_code == 503
            assert response.json()["detail"] == "Cloudflare D1 HTTP API is missing: CLOUDFLARE_API_TOKEN."


def test_d1_http_mode_parses_remote_tables() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-token"
        assert "/d1/database/db-uuid/query" in str(request.url)
        body = json.loads(request.content.decode())
        assert "sqlite_master" in body["sql"]
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": [{"results": [{"name": "schemas"}, {"name": "import_jobs"}]}],
            },
        )

    cfg = CloudflareConfig(
        wrangler_config_path=Path("cloudflare/wrangler.jsonc"),
        d1_database_name="ingestos-db",
        d1_database_id="db-uuid",
        r2_bucket="ingestos-uploads",
        account_id="acc-123",
        api_token="test-token",
    )
    d1 = D1Client(config=cfg, transport=httpx.MockTransport(handler))
    result = asyncio.run(d1.health_check())
    assert result["status"] == "connected"
    assert result["mode"] == "remote"
    assert result["tables"] == ["schemas", "import_jobs"]


def test_d1_api_error_surfaces_message() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"success": False, "errors": [{"message": "Invalid uuid"}]},
        )

    cfg = CloudflareConfig(
        wrangler_config_path=Path("cloudflare/wrangler.jsonc"),
        d1_database_name="ingestos-db",
        d1_database_id="bad-id",
        r2_bucket="ingestos-uploads",
        account_id="acc-123",
        api_token="test-token",
    )
    d1 = D1Client(config=cfg, transport=httpx.MockTransport(handler))
    with pytest.raises(D1Error, match="Invalid uuid"):
        asyncio.run(d1.query("SELECT 1;"))


def test_rejected_d1_credentials_report_configuration_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"success": False})

    cfg = CloudflareConfig(
        wrangler_config_path=Path("cloudflare/wrangler.jsonc"),
        d1_database_name="ingestos-db",
        d1_database_id="db-uuid",
        r2_bucket="ingestos-uploads",
        account_id="acc-123",
        api_token="rejected-token",
    )
    d1 = D1Client(config=cfg, transport=httpx.MockTransport(handler))
    with pytest.raises(ConnectorConfigError, match="CLOUDFLARE_API_TOKEN"):
        asyncio.run(d1.query("SELECT 1;"))
