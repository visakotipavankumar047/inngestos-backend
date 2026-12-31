"""Reusable auth helpers and D1 user queries."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import HTTPException

from app.api.common import run_d1_query
from app.api.security import hash_password
from app.connectors import D1Client


def normalize_email(email: str) -> str:
    cleaned = email.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    return cleaned


async def find_user_by_email(d1: D1Client, email: str) -> list[dict[str, Any]]:
    return await run_d1_query(
        d1,
        "SELECT id, name, email, password_hash FROM users WHERE email = ? LIMIT 1;",
        [email],
    )


async def find_user_by_id(d1: D1Client, user_id: str) -> list[dict[str, Any]]:
    return await run_d1_query(
        d1,
        "SELECT id, name, email FROM users WHERE id = ? LIMIT 1;",
        [user_id],
    )


async def create_user_record(
    d1: D1Client,
    name: str,
    email: str,
    password: str,
) -> str:
    user_id = str(uuid.uuid4())
    pw_hash = hash_password(password)
    await run_d1_query(
        d1,
        "INSERT INTO users (id, name, email, password_hash) VALUES (?, ?, ?, ?);",
        [user_id, name, email, pw_hash],
    )
    await run_d1_query(
        d1,
        "INSERT INTO audit_logs (id, action, entity_type, entity_id, metadata) "
        "VALUES (?, ?, ?, ?, ?);",
        [str(uuid.uuid4()), "user.signup", "user", user_id, "{}"],
    )
    return user_id
