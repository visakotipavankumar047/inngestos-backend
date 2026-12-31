"""Access Worker bindings during a request without affecting native Python."""

from contextvars import ContextVar
from typing import Any

worker_env: ContextVar[Any | None] = ContextVar("worker_env", default=None)
