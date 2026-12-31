#!/bin/sh
set -eu

cd "$(dirname "$0")"
uv run --locked --no-dev --group worker pywrangler sync

# Wrangler includes every Python file under the entrypoint directory.
rm -rf .wrangler/worker
mkdir -p .wrangler/worker
cp -R app worker.py scrypt.mjs .wrangler/worker/
