# IngestOS backend

## Deploy to Cloudflare Workers

Use this backend repository as the Worker build root. The Worker name in `wrangler.jsonc` is `inngestos-backend`. In **Workers & Pages → inngestos-backend → Settings → Builds**, set the deploy command to:

```sh
npx --yes wrangler@4.177.0 deploy
```

The Wrangler build command runs `pywrangler sync` to install WebAssembly-compatible dependencies and stages the entrypoint with the complete `app` package. The Worker uses the D1 `DB` binding already configured in `wrangler.jsonc`.

Before deploying, set the `JWT_SECRET_KEY` Worker secret under **Settings → Variables and Secrets**. You can also run `npx --yes wrangler@4.177.0 secret put JWT_SECRET_KEY` from this directory. Use a securely generated random value. A missing key prevents the Worker from issuing a session after a successful password check.

Set `FRONTEND_ORIGIN` to your deployed frontend's HTTPS origin if it is served separately. The frontend's `NEXT_PUBLIC_API_URL` should point to the deployed Worker URL.

Once deployed, check `/health` for service readiness and `/db/health` for D1 connectivity. The latter should show `worker-binding` as its transport. [Cloudflare Python Worker packages](https://developers.cloudflare.com/workers/languages/python/packages/) · [Build configuration](https://developers.cloudflare.com/workers/ci-cd/builds/configuration/)

## Verify locally with the Worker runtime

```sh
npx --yes wrangler@4.177.0 d1 migrations apply DB --local
npx --yes wrangler@4.177.0 dev --local
```

Local Worker secrets go in `.dev.vars`. The standalone FastAPI app can also run with `uv run uvicorn app.main:app --reload`.
