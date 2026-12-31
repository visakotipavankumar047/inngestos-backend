"""Sign up, sign in, and session routes backed by remote Cloudflare D1."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field

from app.api.auth.functions.auth_functions import (
    create_user_record,
    find_user_by_email,
    find_user_by_id,
    normalize_email,
)
from app.api.common import get_d1
from app.api.security import create_access_token, verify_access_token, verify_password
from app.connectors import D1Client

router = APIRouter(prefix="/api/auth", tags=["auth"])


class SignupRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class SigninRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class PublicUser(BaseModel):
    id: str
    name: str
    email: str


class AuthResponse(BaseModel):
    user: PublicUser
    access_token: str
    token_type: str = "bearer"


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(
    payload: SignupRequest,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> AuthResponse:
    email = normalize_email(payload.email)
    name = payload.name.strip()
    if len(name) < 2:
        raise HTTPException(status_code=400, detail="Enter your name (at least 2 characters).")

    if await find_user_by_email(d1, email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user_id = await create_user_record(d1, name, email, payload.password)
    token = create_access_token(user_id, email)
    return AuthResponse(
        user=PublicUser(id=user_id, name=name, email=email),
        access_token=token,
    )


@router.post("/signin", response_model=AuthResponse)
async def signin(
    payload: SigninRequest,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> AuthResponse:
    email = normalize_email(payload.email)
    rows = await find_user_by_email(d1, email)
    if not rows or not verify_password(payload.password, str(rows[0]["password_hash"])):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    user = rows[0]
    token = create_access_token(str(user["id"]), str(user["email"]))
    return AuthResponse(
        user=PublicUser(id=str(user["id"]), name=str(user["name"]), email=str(user["email"])),
        access_token=token,
    )


@router.get("/me", response_model=PublicUser)
async def me(
    d1: Annotated[D1Client, Depends(get_d1)],
    authorization: Annotated[str | None, Header()] = None,
) -> PublicUser:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token.")
    token = authorization.split(" ", 1)[1].strip()
    claims = verify_access_token(token)
    if not claims or not claims.get("sub"):
        raise HTTPException(status_code=401, detail="Invalid or expired token.")

    rows = await find_user_by_id(d1, str(claims["sub"]))
    if not rows:
        raise HTTPException(status_code=401, detail="Account not found.")
    user = rows[0]
    return PublicUser(id=str(user["id"]), name=str(user["name"]), email=str(user["email"]))
