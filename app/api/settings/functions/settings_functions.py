"""Non-secret integration status helper reusing Cloudflare connectors."""

from __future__ import annotations

import os
from typing import Any

from app.connectors import R2Connector, get_cloudflare_config


def get_integrations_status() -> dict[str, Any]:
    cfg = get_cloudflare_config()
    return {
        "fastapi": {"connected": True, "service": "ingestos-parser"},
        "d1": {
            "configured": cfg.d1_configured,
            "mode": cfg.d1_mode,
            "database_name": cfg.d1_database_name,
        },
        "r2": R2Connector(cfg).status(),
        "openai": {
            "configured": bool(os.getenv("OPENAI_API_KEY", "").strip()),
        },
    }
