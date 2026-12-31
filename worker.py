"""Cloudflare Python Worker entrypoint wrapping the FastAPI app."""

from fastapi.middleware.cors import CORSMiddleware
from workers import WorkerEntrypoint, asgi

from app.main import app
from app.worker_context import worker_env


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        context = worker_env.set(self.env)
        try:
            origins = [
                origin.strip()
                for origin in str(getattr(self.env, "FRONTEND_ORIGIN", "") or "").split(",")
                if origin.strip()
            ]
            handler = CORSMiddleware(
                app,
                allow_origins=origins,
                allow_credentials=True,
                allow_methods=["*"],
                allow_headers=["*"],
            ) if origins else app
            return await asgi.fetch(handler, request, self.env)
        finally:
            worker_env.reset(context)
