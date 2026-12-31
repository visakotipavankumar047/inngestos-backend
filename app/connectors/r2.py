"""Cloudflare R2 connector reading bucket name directly from wrangler.jsonc."""

from __future__ import annotations

from app.connectors.config import CloudflareConfig, get_cloudflare_config


class R2Connector:
    def __init__(self, config: CloudflareConfig | None = None) -> None:
        self.config = config or get_cloudflare_config()

    def status(self) -> dict[str, str | bool]:
        return {
            "bucket": self.config.r2_bucket,
            "source": str(self.config.wrangler_config_path),
            "configured": bool(self.config.r2_bucket),
        }
