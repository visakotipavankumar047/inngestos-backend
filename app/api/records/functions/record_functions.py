"""Reusable D1 operations for browsing, creating, editing, and deleting imported records."""

from __future__ import annotations

import json
import uuid
from typing import Any

from app.api.common import run_d1_query
from app.api.imports.functions.import_functions import resolve_schema_version
from app.connectors import D1Client


def _format_record(row: dict[str, Any]) -> dict[str, Any]:
    try:
        parsed_data = json.loads(str(row.get("data") or "{}"))
    except ValueError:
        parsed_data = {}
    if not isinstance(parsed_data, dict):
        parsed_data = {}
    return {
        "id": str(row["id"]),
        "schema_id": str(row["schema_id"]),
        "schema_version_id": str(row["schema_version_id"]),
        "schema_name": str(row.get("schema_name") or "Unknown"),
        "external_id": str(row["external_id"]),
        "data": parsed_data,
        "import_job_id": row.get("import_job_id"),
        "created_at": str(row.get("created_at") or ""),
        "updated_at": str(row.get("updated_at") or ""),
    }


async def list_records(
    d1: D1Client,
    schema_id: str | None = None,
    search: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if schema_id and schema_id != "all":
        clauses.append("ie.schema_id = ?")
        params.append(schema_id)
    if search and search.strip():
        q = f"%{search.strip().lower()}%"
        clauses.append("(LOWER(ie.external_id) LIKE ? OR LOWER(ie.data) LIKE ?)")
        params.extend([q, q])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    rows = await run_d1_query(
        d1,
        "SELECT ie.id, ie.schema_id, ie.schema_version_id, ie.external_id, "
        "ie.data, ie.import_job_id, ie.created_at, ie.updated_at, "
        "s.name AS schema_name "
        "FROM imported_entities ie "
        "LEFT JOIN schemas s ON s.id = ie.schema_id "
        f"{where_sql} "
        "ORDER BY ie.updated_at DESC LIMIT ?;",
        params,
    )
    return [_format_record(r) for r in rows]


async def get_record(d1: D1Client, record_id: str) -> dict[str, Any] | None:
    rows = await run_d1_query(
        d1,
        "SELECT ie.id, ie.schema_id, ie.schema_version_id, ie.external_id, "
        "ie.data, ie.import_job_id, ie.created_at, ie.updated_at, "
        "s.name AS schema_name "
        "FROM imported_entities ie "
        "LEFT JOIN schemas s ON s.id = ie.schema_id "
        "WHERE ie.id = ? LIMIT 1;",
        [record_id],
    )
    return _format_record(rows[0]) if rows else None


async def create_record(
    d1: D1Client,
    external_id: str,
    data: dict[str, Any],
    schema_id: str | None = None,
) -> dict[str, Any]:
    ver_id: str | None = None
    if schema_id:
        ver_rows = await run_d1_query(
            d1,
            "SELECT id FROM schema_versions WHERE schema_id = ? ORDER BY version DESC LIMIT 1;",
            [schema_id],
        )
        ver_id = str(ver_rows[0]["id"]) if ver_rows else None
    resolved_schema_id, resolved_ver_id = await resolve_schema_version(d1, ver_id)
    rec_id = f"ent_{uuid.uuid4().hex[:8]}"
    await run_d1_query(
        d1,
        "INSERT INTO imported_entities (id, schema_id, schema_version_id, external_id, data) "
        "VALUES (?, ?, ?, ?, ?);",
        [rec_id, resolved_schema_id, resolved_ver_id, external_id.strip(), json.dumps(data)],
    )
    await run_d1_query(
        d1,
        "INSERT INTO audit_logs (id, action, entity_type, entity_id, metadata) "
        "VALUES (?, 'record.created', 'record', ?, ?);",
        [f"aud_{uuid.uuid4().hex[:8]}", rec_id, json.dumps({"external_id": external_id.strip()})],
    )
    created = await get_record(d1, rec_id)
    assert created is not None
    return created


async def update_record(
    d1: D1Client,
    record_id: str,
    data: dict[str, Any],
) -> dict[str, Any] | None:
    existing = await get_record(d1, record_id)
    if not existing:
        return None
    await run_d1_query(
        d1,
        "UPDATE imported_entities SET data = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?;",
        [json.dumps(data), record_id],
    )
    return await get_record(d1, record_id)


async def delete_records(d1: D1Client, record_ids: list[str]) -> int:
    deleted = 0
    for rid in record_ids:
        if await get_record(d1, rid):
            await run_d1_query(d1, "DELETE FROM imported_entities WHERE id = ?;", [rid])
            deleted += 1
    return deleted
