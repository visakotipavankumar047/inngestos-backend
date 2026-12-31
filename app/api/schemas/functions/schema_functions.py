"""Reusable D1 operations for dynamic schema management and versioning."""

from __future__ import annotations

import json
import uuid
from typing import Any

from app.api.common import run_d1_query
from app.api.imports.functions.import_functions import get_schema_fields_for_version
from app.connectors import D1Client


async def list_schemas(d1: D1Client, search: str | None = None) -> list[dict[str, Any]]:
    params: list[Any] = []
    where_sql = ""
    if search and search.strip():
        q = f"%{search.strip().lower()}%"
        where_sql = "WHERE LOWER(s.name) LIKE ? OR LOWER(COALESCE(s.description, '')) LIKE ?"
        params.extend([q, q])

    rows = await run_d1_query(
        d1,
        "SELECT s.id, s.name, s.description, s.created_at, "
        "COALESCE(MAX(sv.version), 1) AS version, "
        "(SELECT id FROM schema_versions v2 WHERE v2.schema_id = s.id ORDER BY v2.version DESC LIMIT 1) AS latest_version_id, "
        "(SELECT COUNT(*) FROM schema_fields sf WHERE sf.schema_version_id = "
        "  (SELECT id FROM schema_versions v3 WHERE v3.schema_id = s.id ORDER BY v3.version DESC LIMIT 1)) AS field_count, "
        "(SELECT COUNT(*) FROM imported_entities ie WHERE ie.schema_id = s.id) AS record_count "
        "FROM schemas s "
        "LEFT JOIN schema_versions sv ON sv.schema_id = s.id "
        f"{where_sql} "
        "GROUP BY s.id ORDER BY s.created_at DESC;",
        params,
    )
    return [
        {
            "id": str(r["id"]),
            "name": str(r["name"]),
            "description": str(r.get("description") or ""),
            "version": int(r.get("version") or 1),
            "latest_version_id": r.get("latest_version_id"),
            "field_count": int(r.get("field_count") or 0),
            "record_count": int(r.get("record_count") or 0),
            "created_at": str(r.get("created_at") or ""),
        }
        for r in rows
    ]


async def get_schema_detail(d1: D1Client, schema_id: str) -> dict[str, Any] | None:
    rows = await run_d1_query(
        d1,
        "SELECT id, name, description, created_at FROM schemas WHERE id = ? LIMIT 1;",
        [schema_id],
    )
    if not rows:
        return None
    schema = rows[0]
    versions = await run_d1_query(
        d1,
        "SELECT id, version, created_at FROM schema_versions "
        "WHERE schema_id = ? ORDER BY version DESC;",
        [schema_id],
    )
    latest_ver_id = str(versions[0]["id"]) if versions else None
    latest_version = int(versions[0]["version"]) if versions else 1
    fields = (
        await get_schema_fields_for_version(d1, latest_ver_id)
        if latest_ver_id
        else []
    )
    return {
        "id": str(schema["id"]),
        "name": str(schema["name"]),
        "description": str(schema.get("description") or ""),
        "version": latest_version,
        "latest_version_id": latest_ver_id,
        "versions": versions,
        "fields": fields,
        "created_at": str(schema.get("created_at") or ""),
    }


async def _insert_fields(
    d1: D1Client,
    schema_version_id: str,
    fields: list[dict[str, Any]],
) -> None:
    for f in fields:
        rules = json.dumps(f.get("validation_rules") or {})
        aliases = json.dumps(f.get("aliases") or [])
        await run_d1_query(
            d1,
            "INSERT INTO schema_fields "
            "(id, schema_version_id, field_name, data_type, is_required, is_unique, default_value, validation_rules, aliases) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);",
            [
                f"sf_{uuid.uuid4().hex[:8]}",
                schema_version_id,
                str(f["field_name"]).strip(),
                str(f.get("data_type") or "string"),
                1 if f.get("is_required") else 0,
                1 if f.get("is_unique") else 0,
                f.get("default_value") or None,
                rules,
                aliases,
            ],
        )


async def create_schema(
    d1: D1Client,
    name: str,
    description: str = "",
) -> dict[str, Any]:
    schema_id = f"sch_{uuid.uuid4().hex[:8]}"
    ver_id = f"sv_{uuid.uuid4().hex[:8]}"
    await run_d1_query(
        d1,
        "INSERT INTO schemas (id, name, description) VALUES (?, ?, ?);",
        [schema_id, name.strip(), description.strip()],
    )
    await run_d1_query(
        d1,
        "INSERT INTO schema_versions (id, schema_id, version) VALUES (?, ?, 1);",
        [ver_id, schema_id],
    )
    await _insert_fields(
        d1,
        ver_id,
        [
            {
                "field_name": "external_id",
                "data_type": "string",
                "is_required": False,
                "is_unique": True,
                "aliases": ["id", "code"],
            }
        ],
    )
    await run_d1_query(
        d1,
        "INSERT INTO audit_logs (id, action, entity_type, entity_id, metadata) "
        "VALUES (?, 'schema.created', 'schema', ?, ?);",
        [f"aud_{uuid.uuid4().hex[:8]}", schema_id, json.dumps({"name": name.strip()})],
    )
    detail = await get_schema_detail(d1, schema_id)
    assert detail is not None
    return detail


async def duplicate_schema(d1: D1Client, schema_id: str) -> dict[str, Any] | None:
    source = await get_schema_detail(d1, schema_id)
    if not source:
        return None
    copy_name = f"{source['name']} Copy {uuid.uuid4().hex[:4]}"
    new_id = f"sch_{uuid.uuid4().hex[:8]}"
    new_ver_id = f"sv_{uuid.uuid4().hex[:8]}"
    await run_d1_query(
        d1,
        "INSERT INTO schemas (id, name, description) VALUES (?, ?, ?);",
        [new_id, copy_name, source["description"]],
    )
    await run_d1_query(
        d1,
        "INSERT INTO schema_versions (id, schema_id, version) VALUES (?, ?, 1);",
        [new_ver_id, new_id],
    )
    await _insert_fields(d1, new_ver_id, source["fields"])
    await run_d1_query(
        d1,
        "INSERT INTO audit_logs (id, action, entity_type, entity_id, metadata) "
        "VALUES (?, 'schema.duplicated', 'schema', ?, ?);",
        [f"aud_{uuid.uuid4().hex[:8]}", new_id, json.dumps({"source_schema_id": schema_id})],
    )
    return await get_schema_detail(d1, new_id)


async def publish_schema_version(
    d1: D1Client,
    schema_id: str,
    fields: list[dict[str, Any]],
) -> dict[str, Any] | None:
    detail = await get_schema_detail(d1, schema_id)
    if not detail:
        return None
    next_version = int(detail["version"]) + 1
    new_ver_id = f"sv_{uuid.uuid4().hex[:8]}"
    await run_d1_query(
        d1,
        "INSERT INTO schema_versions (id, schema_id, version) VALUES (?, ?, ?);",
        [new_ver_id, schema_id, next_version],
    )
    await _insert_fields(d1, new_ver_id, fields)
    await run_d1_query(
        d1,
        "INSERT INTO audit_logs (id, action, entity_type, entity_id, metadata) "
        "VALUES (?, 'schema.version_published', 'schema', ?, ?);",
        [
            f"aud_{uuid.uuid4().hex[:8]}",
            schema_id,
            json.dumps({"version": next_version, "field_count": len(fields)}),
        ],
    )
    return await get_schema_detail(d1, schema_id)
