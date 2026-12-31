"""Reusable D1 query functions for audit log activity."""

from __future__ import annotations

import json
from typing import Any

from app.api.common import run_d1_query
from app.connectors import D1Client


async def list_activity(
    d1: D1Client,
    action: str | None = None,
    entity_type: str | None = None,
    search: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if action and action != "all":
        clauses.append("action = ?")
        params.append(action)
    if entity_type and entity_type != "all":
        clauses.append("entity_type = ?")
        params.append(entity_type)
    if search and search.strip():
        q = f"%{search.strip().lower()}%"
        clauses.append(
            "(LOWER(action) LIKE ? OR LOWER(COALESCE(entity_id, '')) LIKE ? "
            "OR LOWER(COALESCE(import_job_id, '')) LIKE ? OR LOWER(COALESCE(metadata, '')) LIKE ?)"
        )
        params.extend([q, q, q, q])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    rows = await run_d1_query(
        d1,
        "SELECT id, import_job_id, action, entity_type, entity_id, metadata, created_at "
        f"FROM audit_logs {where_sql} ORDER BY created_at DESC LIMIT ?;",
        params,
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        try:
            meta = json.loads(str(r.get("metadata") or "{}"))
        except ValueError:
            meta = {}
        out.append(
            {
                "id": str(r["id"]),
                "import_job_id": r.get("import_job_id"),
                "action": str(r.get("action") or ""),
                "entity_type": str(r.get("entity_type") or "system"),
                "entity_id": str(r.get("entity_id") or ""),
                "metadata": meta if isinstance(meta, dict) else {},
                "created_at": str(r.get("created_at") or ""),
            }
        )
    return out
