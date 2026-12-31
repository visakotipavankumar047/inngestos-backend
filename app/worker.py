"""Cloudflare Python Worker entrypoint wrapping the FastAPI app."""

from workers import asgi

from app.main import app

Default = asgi.entrypoint(app)
