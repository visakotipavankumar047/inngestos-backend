"""Dashboard overview & R2 storage routes backed by remote Cloudflare D1."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.common import get_d1
from app.api.dashboard.functions.dashboard_functions import (
    RANGE_DAYS,
    get_activity_series,
    get_data_quality_summary,
    get_overview_metrics,
    get_r2_storage_summary,
    get_recent_activity,
    get_recent_imports,
)
from app.connectors import D1Client

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/overview")
async def dashboard_overview(
    d1: Annotated[D1Client, Depends(get_d1)],
    range: str = Query(default="7d", description="Date window: 7d, 30d, or 90d"),
) -> dict[str, Any]:
    days = RANGE_DAYS.get(range.lower())
    if days is None:
        raise HTTPException(status_code=400, detail="Invalid range. Use 7d, 30d, or 90d.")

    return {
        "range": range.lower(),
        "metrics": await get_overview_metrics(d1, days),
        "activity": await get_activity_series(d1, days),
        "quality": await get_data_quality_summary(d1, days),
        "recent_imports": await get_recent_imports(d1),
        "events": await get_recent_activity(d1),
        "storage": await get_r2_storage_summary(d1),
    }


@router.get("/storage")
async def dashboard_storage(
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    return await get_r2_storage_summary(d1)
