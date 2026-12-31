"""Reusable D1 operations for reusable column mapping templates."""

from __future__ import annotations

import json
import uuid
from typing import Any

from app.api.common import run_d1_query
from app.api.imports.functions.import_functions import resolve_schema_version
from app.connectors import D1Client


def _format_template(row: dict[str, Any]) -> dict[str, Any]:
    raw_map = row.get("mappings") or "{}"
    try:
        parsed_map = json.loads(str(raw_map))
    except ValueError:
        parsed_map = {}
    if not isinstance(parsed_map, dict):
        parsed_map = {}
    schema_name = row.get("schema_name")
    schema_ver = row.get("schema_version")
    return {
        "id": str(row["id"]),
        "name": str(row["name"]),
        "schema_version_id": str(row["schema_version_id"]),
        "target_schema": f"{schema_name} v{schema_ver}" if schema_name else "Unassigned",
        "mappings": parsed_map,
        "field_count": len(parsed_map),
        "created_at": str(row.get("created_at") or ""),
    }


async def list_templates(d1: D1Client, search: str | None = None) -> list[dict[str, Any]]:
    params: list[Any] = []
    where_sql = ""
    if search and search.strip():
        q = f"%{search.strip().lower()}%"
        where_sql = "WHERE LOWER(t.name) LIKE ? OR LOWER(COALESCE(s.name, '')) LIKE ?"
        params.extend([q, q])

    rows = await run_d1_query(
        d1,
        "SELECT t.id, t.name, t.schema_version_id, t.mappings, t.created_at, "
        "s.name AS schema_name, sv.version AS schema_version "
        "FROM mapping_templates t "
        "LEFT JOIN schema_versions sv ON sv.id = t.schema_version_id "
        "LEFT JOIN schemas s ON s.id = sv.schema_id "
        f"{where_sql} "
        "ORDER BY t.created_at DESC;",
        params,
    )
    return [_format_template(r) for r in rows]


async def get_template(d1: D1Client, template_id: str) -> dict[str, Any] | None:
    rows = await run_d1_query(
        d1,
        "SELECT t.id, t.name, t.schema_version_id, t.mappings, t.created_at, "
        "s.name AS schema_name, sv.version AS schema_version "
        "FROM mapping_templates t "
        "LEFT JOIN schema_versions sv ON sv.id = t.schema_version_id "
        "LEFT JOIN schemas s ON s.id = sv.schema_id "
        "WHERE t.id = ? LIMIT 1;",
        [template_id],
    )
    return _format_template(rows[0]) if rows else None


async def create_template(
    d1: D1Client,
    name: str,
    mappings: dict[str, str],
    schema_version_id: str | None = None,
) -> dict[str, Any]:
    _, resolved_ver_id = await resolve_schema_version(d1, schema_version_id)
    tpl_id = f"tpl_{uuid.uuid4().hex[:8]}"
    await run_d1_query(
        d1,
        "INSERT INTO mapping_templates (id, schema_version_id, name, mappings) "
        "VALUES (?, ?, ?, ?);",
        [tpl_id, resolved_ver_id, name.strip(), json.dumps(mappings)],
    )
    await run_d1_query(
        d1,
        "INSERT INTO audit_logs (id, action, entity_type, entity_id, metadata) "
        "VALUES (?, 'template.created', 'template', ?, ?);",
        [f"aud_{uuid.uuid4().hex[:8]}", tpl_id, json.dumps({"name": name.strip()})],
    )
    created = await get_template(d1, tpl_id)
    assert created is not None
    return created


async def update_template(
    d1: D1Client,
    template_id: str,
    name: str,
    mappings: dict[str, str],
) -> dict[str, Any] | None:
    existing = await get_template(d1, template_id)
    if not existing:
        return None
    await run_d1_query(
        d1,
        "UPDATE mapping_templates SET name = ?, mappings = ? WHERE id = ?;",
        [name.strip(), json.dumps(mappings), template_id],
    )
    return await get_template(d1, template_id)


async def duplicate_template(d1: D1Client, template_id: str) -> dict[str, Any] | None:
    existing = await get_template(d1, template_id)
    if not existing:
        return None
    return await create_template(
        d1,
        name=f"{existing['name']} Copy",
        mappings=existing["mappings"],
        schema_version_id=existing["schema_version_id"],
    )


async def delete_template(d1: D1Client, template_id: str) -> bool:
    existing = await get_template(d1, template_id)
    if not existing:
        return False
    await run_d1_query(d1, "DELETE FROM mapping_templates WHERE id = ?;", [template_id])
    return True
