# Backend Connectors

All Cloudflare integrations live here and read directly from `backend/cloudflare/wrangler.jsonc` — **no copied IDs or API tokens needed in `backend/.env` for local dev**.

| File | Responsibility |
|------|----------------|
| `config.py` | Reads the Cloudflare account, D1 database, and R2 bucket from `backend/cloudflare/wrangler.jsonc`. `CLOUDFLARE_ACCOUNT_ID` can override the configured account. |
| `d1.py` | Queries remote Cloudflare D1 through your logged-in Wrangler session in local development or the HTTP API with `CLOUDFLARE_API_TOKEN`. The Docker runtime requires HTTP. |
| `r2.py` | Exposes the configured R2 bucket (`ingestos-uploads`) from `wrangler.jsonc` |

## Quick troubleshooting

- **`Wrangler config not found`**: Make sure `backend/cloudflare/wrangler.jsonc` exists (or set `WRANGLER_CONFIG_PATH`).
- **Wrangler auth error**: Run `npx wrangler whoami` to confirm you are logged into Cloudflare.
- **Check live remote tables via CLI**:
  ```bash
  npx wrangler d1 execute ingestos-db --config backend/cloudflare/wrangler.jsonc --remote --command "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
  ```
