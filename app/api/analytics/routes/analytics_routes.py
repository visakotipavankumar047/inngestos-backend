"""FastAPI routes for /api/analytics (reuses RANGE_DAYS from dashboard)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.analytics.functions.analytics_functions import get_analytics_bundle
from app.api.common import get_d1
from app.api.dashboard.functions.dashboard_functions import RANGE_DAYS
from app.connectors import D1Client

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


@router.get("")
async def analytics_overview(
    d1: Annotated[D1Client, Depends(get_d1)],
    range: str = Query(default="30d"),
) -> dict[str, Any]:
    days = RANGE_DAYS.get(range.lower())
    if days is None:
        raise HTTPException(status_code=400, detail="Invalid range. Use 7d, 30d, or 90d.")
    return {"range": range.lower(), **(await get_analytics_bundle(d1, days))}
