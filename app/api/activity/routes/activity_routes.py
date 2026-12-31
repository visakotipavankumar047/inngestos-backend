"""FastAPI routes for /api/activity audit logs."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.api.activity.functions.activity_functions import list_activity
from app.api.common import get_d1
from app.connectors import D1Client

router = APIRouter(prefix="/api/activity", tags=["activity"])


@router.get("")
async def get_activity(
    d1: Annotated[D1Client, Depends(get_d1)],
    action: str | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
) -> dict[str, Any]:
    return {
        "events": await list_activity(
            d1,
            action=action,
            entity_type=entity_type,
            search=search,
            limit=limit,
        )
    }
