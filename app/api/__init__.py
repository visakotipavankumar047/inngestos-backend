"""FastAPI route modules organized by page (each with functions/ and routes/)."""

from app.api.activity import router as activity_router
from app.api.analytics import router as analytics_router
from app.api.auth import router as auth_router
from app.api.dashboard import router as dashboard_router
from app.api.imports import router as imports_router
from app.api.records import router as records_router
from app.api.schemas import router as schemas_router
from app.api.settings import router as settings_router
from app.api.templates import router as templates_router

__all__ = [
    "activity_router",
    "analytics_router",
    "auth_router",
    "dashboard_router",
    "imports_router",
    "records_router",
    "schemas_router",
    "settings_router",
    "templates_router",
]
