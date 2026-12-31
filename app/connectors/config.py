"""Central configuration reading directly from backend/cloudflare/wrangler.jsonc."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from app.worker_context import worker_env

DEFAULT_WRANGLER_CONFIG = (
    Path(__file__).resolve().parents[2] / "cloudflare" / "wrangler.jsonc"
)


class ConnectorConfigError(RuntimeError):
    """Raised when wrangler.jsonc or a required connector setting is invalid."""


@dataclass(frozen=True)
class CloudflareConfig:
    wrangler_config_path: Path
    d1_database_name: str
    d1_database_id: str
    r2_bucket: str
    account_id: str = ""
    api_token: str = ""
    d1_timeout_seconds: float = 15.0
    require_http_api: bool = False
    worker_binding: bool = False

    @property
    def uses_http_api(self) -> bool:
        return bool(self.account_id and self.d1_database_id and self.api_token)

    @property
    def d1_mode(self) -> str:
        if self.worker_binding:
            return "worker-binding"
        return "http-api" if self.require_http_api or self.uses_http_api else "wrangler-cli"

    @property
    def d1_configured(self) -> bool:
        return bool(self.d1_database_name and self.d1_database_id)


def _strip_jsonc_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    text = re.sub(r"(?m)^\s*//.*$", "", text)
    return text


def load_wrangler_config(path: Path | None = None) -> dict:
    cfg_path = path or Path(os.getenv("WRANGLER_CONFIG_PATH", str(DEFAULT_WRANGLER_CONFIG)))
    if not cfg_path.is_file():
        raise ConnectorConfigError(f"Wrangler config not found: {cfg_path}")
    raw = cfg_path.read_text(encoding="utf-8")
    try:
        return json.loads(_strip_jsonc_comments(raw))
    except json.JSONDecodeError as exc:
        raise ConnectorConfigError(f"Invalid JSONC in {cfg_path}: {exc.msg}") from exc


def get_cloudflare_config(wrangler_path: Path | None = None) -> CloudflareConfig:
    env = worker_env.get()
    if env is not None:
        return CloudflareConfig(
            wrangler_config_path=DEFAULT_WRANGLER_CONFIG,
            d1_database_name=str(env.D1_DATABASE_NAME),
            d1_database_id=str(env.D1_DATABASE_ID),
            r2_bucket=str(env.R2_BUCKET),
            worker_binding=True,
        )

    cfg_path = wrangler_path or Path(
        os.getenv("WRANGLER_CONFIG_PATH", str(DEFAULT_WRANGLER_CONFIG))
    )
    data = load_wrangler_config(cfg_path)
    d1_list = data.get("d1_databases") or []
    r2_list = data.get("r2_buckets") or []

    if not d1_list:
        raise ConnectorConfigError(f"No d1_databases entry found in {cfg_path}")

    d1_entry = d1_list[0]
    r2_entry = r2_list[0] if r2_list else {}

    timeout_raw = os.getenv("CLOUDFLARE_D1_TIMEOUT_SECONDS", "15").strip()
    try:
        timeout = float(timeout_raw)
    except ValueError:
        timeout = 15.0

    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    return CloudflareConfig(
        wrangler_config_path=cfg_path,
        d1_database_name=str(d1_entry.get("database_name", "")).strip(),
        d1_database_id=str(d1_entry.get("database_id", "")).strip(),
        r2_bucket=str(r2_entry.get("bucket_name", "")).strip(),
        account_id=account_id or str(data.get("account_id") or "").strip(),
        api_token=os.getenv("CLOUDFLARE_API_TOKEN", "").strip(),
        d1_timeout_seconds=timeout,
        require_http_api=os.getenv("CLOUDFLARE_D1_REQUIRE_HTTP") == "1",
    )
