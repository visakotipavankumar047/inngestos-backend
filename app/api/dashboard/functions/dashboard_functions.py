"""Reusable D1 & R2 query functions for the Dashboard overview API."""

from __future__ import annotations

from typing import Any

from app.api.common import run_d1_query
from app.connectors import D1Client, R2Connector

RANGE_DAYS: dict[str, int] = {"7d": 7, "30d": 30, "90d": 90}


async def get_overview_metrics(d1: D1Client, days: int) -> dict[str, Any]:
    rows = await run_d1_query(
        d1,
        "SELECT "
        "COUNT(*) AS total_imports, "
        "COALESCE(SUM(total_rows), 0) AS records_processed, "
        "COALESCE(SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END), 0) AS successful_imports, "
        "COALESCE(SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END), 0) AS failed_imports, "
        "COALESCE(SUM(failed_rows), 0) AS records_needing_review, "
        "COALESCE(AVG(processing_time_ms), 0) AS avg_processing_ms "
        "FROM import_jobs "
        "WHERE datetime(created_at) >= datetime('now', ?);",
        [f"-{days} days"],
    )
    row = rows[0] if rows else {}
    total = int(row.get("total_imports") or 0)
    successful = int(row.get("successful_imports") or 0)
    success_rate = round((successful / total) * 100, 1) if total > 0 else 0.0
    return {
        "total_imports": total,
        "records_processed": int(row.get("records_processed") or 0),
        "success_rate": success_rate,
        "records_needing_review": int(row.get("records_needing_review") or 0),
        "avg_processing_ms": round(float(row.get("avg_processing_ms") or 0)),
        "successful_imports": successful,
        "failed_imports": int(row.get("failed_imports") or 0),
    }


async def get_activity_series(d1: D1Client, days: int) -> list[dict[str, Any]]:
    rows = await run_d1_query(
        d1,
        "SELECT "
        "date(created_at) AS label, "
        "COALESCE(SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END), 0) AS successful, "
        "COALESCE(SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END), 0) AS failed "
        "FROM import_jobs "
        "WHERE datetime(created_at) >= datetime('now', ?) "
        "GROUP BY date(created_at) "
        "ORDER BY label ASC;",
        [f"-{days} days"],
    )
    return [
        {
            "label": str(r.get("label") or ""),
            "successful": int(r.get("successful") or 0),
            "failed": int(r.get("failed") or 0),
        }
        for r in rows
    ]


async def get_data_quality_summary(d1: D1Client, days: int) -> list[dict[str, Any]]:
    rec_rows = await run_d1_query(
        d1,
        "SELECT "
        "COUNT(*) AS total, "
        "COALESCE(SUM(CASE WHEN status = 'valid' THEN 1 ELSE 0 END), 0) AS valid_count "
        "FROM import_records "
        "WHERE datetime(created_at) >= datetime('now', ?);",
        [f"-{days} days"],
    )
    err_rows = await run_d1_query(
        d1,
        "SELECT "
        "COALESCE(SUM(CASE WHEN error_code = 'REQUIRED_MISSING' THEN 1 ELSE 0 END), 0) AS missing_required, "
        "COALESCE(SUM(CASE WHEN error_code = 'DUPLICATE_VALUE' THEN 1 ELSE 0 END), 0) AS duplicate_ids, "
        "COALESCE(SUM(CASE WHEN error_code NOT IN ('REQUIRED_MISSING', 'DUPLICATE_VALUE') THEN 1 ELSE 0 END), 0) AS format_errors "
        "FROM validation_errors "
        "WHERE datetime(created_at) >= datetime('now', ?);",
        [f"-{days} days"],
    )
    total = int((rec_rows[0] if rec_rows else {}).get("total") or 0)
    valid_count = int((rec_rows[0] if rec_rows else {}).get("valid_count") or 0)
    err = err_rows[0] if err_rows else {}
    missing_req = int(err.get("missing_required") or 0)
    duplicates = int(err.get("duplicate_ids") or 0)
    format_errs = int(err.get("format_errors") or 0)

    def pct(count: int) -> float:
        return round((count / total) * 100, 1) if total > 0 else 0.0

    return [
        {"label": "Valid records", "count": valid_count, "share": pct(valid_count), "tone": "signal"},
        {"label": "Format errors", "count": format_errs, "share": pct(format_errs), "tone": "neutral"},
        {"label": "Missing required", "count": missing_req, "share": pct(missing_req), "tone": "danger"},
        {"label": "Duplicate IDs", "count": duplicates, "share": pct(duplicates), "tone": "danger"},
    ]


async def get_recent_imports(d1: D1Client, limit: int = 10) -> list[dict[str, Any]]:
    rows = await run_d1_query(
        d1,
        "SELECT "
        "j.id, j.file_name, j.file_type, j.total_rows, j.status, j.storage_key, j.created_at, "
        "s.name AS schema_name, sv.version AS schema_version "
        "FROM import_jobs j "
        "LEFT JOIN schema_versions sv ON sv.id = j.schema_version_id "
        "LEFT JOIN schemas s ON s.id = sv.schema_id "
        "ORDER BY j.created_at DESC "
        "LIMIT ?;",
        [limit],
    )
    return [
        {
            "id": str(r.get("id") or ""),
            "file_name": str(r.get("file_name") or ""),
            "file_type": str(r.get("file_type") or "").upper(),
            "target_schema": (
                f"{r['schema_name']} v{r['schema_version']}"
                if r.get("schema_name")
                else "Unassigned"
            ),
            "total_records": int(r.get("total_rows") or 0),
            "status": str(r.get("status") or "pending"),
            "storage_key": r.get("storage_key"),
            "timestamp": str(r.get("created_at") or ""),
        }
        for r in rows
    ]


async def get_recent_activity(d1: D1Client, limit: int = 10) -> list[dict[str, Any]]:
    rows = await run_d1_query(
        d1,
        "SELECT id, action, entity_type, entity_id, created_at "
        "FROM audit_logs "
        "ORDER BY created_at DESC "
        "LIMIT ?;",
        [limit],
    )
    return [
        {
            "id": str(r.get("id") or ""),
            "action": str(r.get("action") or ""),
            "detail": f"{r.get('entity_type') or 'system'} {r.get('entity_id') or ''}".strip(),
            "time": str(r.get("created_at") or ""),
        }
        for r in rows
    ]


async def get_r2_storage_summary(d1: D1Client) -> dict[str, Any]:
    r2_status = R2Connector().status()
    rows = await run_d1_query(
        d1,
        "SELECT COUNT(*) AS object_count, COALESCE(SUM(size_bytes), 0) AS total_bytes "
        "FROM r2_objects WHERE bucket_name = ?;",
        [str(r2_status["bucket"])],
    )
    row = rows[0] if rows else {}
    return {
        **r2_status,
        "object_count": int(row.get("object_count") or 0),
        "total_bytes": int(row.get("total_bytes") or 0),
    }
