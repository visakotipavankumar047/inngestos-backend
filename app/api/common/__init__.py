"""Shared reusable helpers for all backend API page modules."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from app.connectors import ConnectorConfigError, D1Client, D1Error


def get_d1() -> D1Client:
    try:
        return D1Client()
    except ConnectorConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


async def run_d1_query(
    d1: D1Client,
    sql: str,
    params: list[Any] | None = None,
) -> list[dict[str, Any]]:
    """Execute a D1 query and translate connector errors into HTTP responses."""
    try:
        return await d1.query(sql, params)
    except ConnectorConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except D1Error as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
