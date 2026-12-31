"""FastAPI routes for /api/settings (non-secret integration status only)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.api.settings.functions.settings_functions import get_integrations_status

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("/status")
def settings_status() -> dict[str, Any]:
    return get_integrations_status()
