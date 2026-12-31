"""Remote Cloudflare D1 connector using wrangler.jsonc directly.

Uses your logged-in Wrangler CLI session by default (no API token or copied
IDs needed in backend/.env). The Docker runtime uses the D1 HTTP API with
CLOUDFLARE_API_TOKEN and the configured Cloudflare account and database.
"""

from __future__ import annotations

import asyncio
import json
import tempfile
from typing import Any

import httpx

from app.connectors.config import CloudflareConfig, ConnectorConfigError, get_cloudflare_config
from app.worker_context import worker_env

CF_API_BASE = "https://api.cloudflare.com/client/v4"


class D1Error(RuntimeError):
    """Raised when a remote Cloudflare D1 query fails."""


def _sql_literal(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    escaped = str(value).replace("'", "''")
    return f"'{escaped}'"


def _interpolate_sql(sql: str, params: list[Any] | None) -> str:
    if not params:
        return sql
    parts = sql.split("?")
    if len(parts) != len(params) + 1:
        raise D1Error("D1 query parameter count does not match its placeholders.")
    return "".join(part + _sql_literal(value) for part, value in zip(parts, params)) + parts[-1]


class D1Client:
    def __init__(
        self,
        config: CloudflareConfig | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.config = config or get_cloudflare_config()
        self._transport = transport
        env = worker_env.get()
        self._binding = env.DB if env is not None else None

    @property
    def endpoint(self) -> str:
        return (
            f"{CF_API_BASE}/accounts/{self.config.account_id}"
            f"/d1/database/{self.config.d1_database_id}/query"
        )

    async def query(
        self,
        sql: str,
        params: list[Any] | None = None,
    ) -> list[dict[str, Any]]:
        if self._binding is not None:
            try:
                result = await self._prepare_binding(sql, params).all()
                return result.results
            except Exception as exc:
                raise D1Error(f"Cloudflare D1 binding error: {exc}") from exc
        if self.config.d1_mode == "http-api" or self._transport is not None:
            return await self._query_http(sql, params)
        return await self._query_wrangler(sql, params)

    def _prepare_binding(self, sql: str, params: list[Any] | None) -> Any:
        statement = self._binding.prepare(sql)
        return statement.bind(*params) if params else statement

    async def _query_http(
        self,
        sql: str,
        params: list[Any] | None = None,
    ) -> list[dict[str, Any]]:
        payload: dict[str, Any] = {"sql": sql}
        if params:
            payload["params"] = params

        result_sets = await self._post_query(payload)
        return list(result_sets[0].get("results") or []) if result_sets else []

    async def _post_query(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        settings = {
            "CLOUDFLARE_API_TOKEN": self.config.api_token,
            "CLOUDFLARE_ACCOUNT_ID (or account_id in wrangler.jsonc)": self.config.account_id,
            "D1 database_id in wrangler.jsonc": self.config.d1_database_id,
        }
        missing = [name for name, value in settings.items() if not value]
        if missing:
            raise ConnectorConfigError(f"Cloudflare D1 HTTP API is missing: {', '.join(missing)}.")

        headers = {
            "Authorization": f"Bearer {self.config.api_token}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(
                timeout=self.config.d1_timeout_seconds,
                transport=self._transport,
            ) as client:
                response = await client.post(self.endpoint, headers=headers, json=payload)
        except httpx.HTTPError as exc:
            raise D1Error(f"Failed to reach Cloudflare D1 API ({type(exc).__name__}).") from exc

        if response.status_code in (401, 403):
            raise ConnectorConfigError(
                "Cloudflare rejected the D1 credentials. Check that CLOUDFLARE_API_TOKEN "
                "is active and has D1 Edit access to the configured account."
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise D1Error(
                f"Cloudflare D1 returned non-JSON response (HTTP {response.status_code})."
            ) from exc

        if response.status_code >= 400 or not body.get("success", False):
            errors = body.get("errors") or []
            message = (
                "; ".join(str(err.get("message", err)) for err in errors)
                or f"HTTP {response.status_code}"
            )
            raise D1Error(f"Cloudflare D1 error: {message}")

        return body.get("result") or []

    async def _query_wrangler(
        self,
        sql: str,
        params: list[Any] | None = None,
        *,
        sql_file: str | None = None,
    ) -> list[dict[str, Any]]:
        command_sql = _interpolate_sql(sql, params)
        cmd = [
            "npx",
            "wrangler",
            "d1",
            "execute",
            self.config.d1_database_name,
            "--config",
            str(self.config.wrangler_config_path),
            "--remote",
            "--json",
        ]
        cmd.extend(["--file", sql_file, "--yes"] if sql_file else ["--command", command_sql])
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(),
                timeout=self.config.d1_timeout_seconds,
            )
        except TimeoutError as exc:
            raise D1Error("Wrangler D1 command timed out.") from exc
        except FileNotFoundError as exc:
            raise D1Error("npx/wrangler not found on PATH.") from exc

        if proc.returncode != 0:
            err = (stderr or stdout).decode("utf-8", errors="replace").strip()
            raise D1Error(f"Wrangler D1 error: {err}")

        raw = stdout.decode("utf-8", errors="replace").strip()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise D1Error(f"Unexpected Wrangler JSON output: {raw[:200]}") from exc

        if isinstance(data, list) and data:
            return list(data[0].get("results") or [])
        return []

    async def query_batch(self, statements: list[tuple[str, list[Any] | None]]) -> None:
        """Execute multiple SQL statements in one remote call to avoid per-row overhead."""
        if not statements:
            return
        if self._binding is not None:
            try:
                await self._binding.batch([
                    self._prepare_binding(sql, params) for sql, params in statements
                ])
            except Exception as exc:
                raise D1Error(f"Cloudflare D1 binding error: {exc}") from exc
            return
        if self.config.d1_mode == "http-api" or self._transport is not None:
            await self._post_query({
                "batch": [{"sql": sql, "params": params or []} for sql, params in statements],
            })
            return

        joined_sql = "\n".join(
            _interpolate_sql(sql, params).rstrip(";") + ";" for sql, params in statements
        )
        if len(joined_sql.encode()) <= 100_000:
            await self._query_wrangler(joined_sql)
            return
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".sql") as sql_file:
            sql_file.write(joined_sql)
            sql_file.flush()
            await self._query_wrangler("", sql_file=sql_file.name)

    async def health_check(self) -> dict[str, Any]:
        """Verify live connectivity to remote D1 and return user tables."""
        rows = await self.query(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' AND name NOT LIKE '_cf_%' "
            "ORDER BY name;"
        )
        return {
            "status": "connected",
            "mode": "remote",
            "transport": self.config.d1_mode,
            "database_name": self.config.d1_database_name,
            "database_id": self.config.d1_database_id,
            "tables": [row["name"] for row in rows if "name" in row],
        }
