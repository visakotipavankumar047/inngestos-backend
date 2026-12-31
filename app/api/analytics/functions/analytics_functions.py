"""Reusable D1 aggregations for Analytics (reuses Dashboard query helpers)."""

from __future__ import annotations

from typing import Any

from app.api.common import run_d1_query
from app.api.dashboard.functions.dashboard_functions import (
    get_activity_series,
    get_data_quality_summary,
    get_overview_metrics,
)
from app.connectors import D1Client


async def get_analytics_bundle(d1: D1Client, days: int) -> dict[str, Any]:
    since = f"-{days} days"
    metrics = await get_overview_metrics(d1, days)
    activity = await get_activity_series(d1, days)
    quality = await get_data_quality_summary(d1, days)

    by_file_rows = await run_d1_query(
        d1,
        "SELECT UPPER(file_type) AS label, COUNT(*) AS count "
        "FROM import_jobs WHERE datetime(created_at) >= datetime('now', ?) "
        "GROUP BY UPPER(file_type) ORDER BY count DESC;",
        [since],
    )
    by_schema_rows = await run_d1_query(
        d1,
        "SELECT COALESCE(s.name, 'Unassigned') AS label, COUNT(*) AS count "
        "FROM import_jobs j "
        "LEFT JOIN schema_versions sv ON sv.id = j.schema_version_id "
        "LEFT JOIN schemas s ON s.id = sv.schema_id "
        "WHERE datetime(j.created_at) >= datetime('now', ?) "
        "GROUP BY COALESCE(s.name, 'Unassigned') ORDER BY count DESC;",
        [since],
    )
    method_rows = await run_d1_query(
        d1,
        "SELECT COALESCE(matching_method, 'unmatched') AS label, COUNT(*) AS count "
        "FROM column_mappings GROUP BY COALESCE(matching_method, 'unmatched') "
        "ORDER BY count DESC;",
    )
    return {
        "metrics": metrics,
        "activity": activity,
        "quality": quality,
        "by_file_type": [
            {"label": str(r["label"]), "count": int(r["count"] or 0)} for r in by_file_rows
        ],
        "by_schema": [
            {"label": str(r["label"]), "count": int(r["count"] or 0)} for r in by_schema_rows
        ],
        "mapping_methods": [
            {"label": str(r["label"]), "count": int(r["count"] or 0)} for r in method_rows
        ],
    }
