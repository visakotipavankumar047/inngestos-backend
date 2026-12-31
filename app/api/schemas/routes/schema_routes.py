"""FastAPI routes for dynamic schema management and versioning."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.api.common import get_d1
from app.api.schemas.functions.schema_functions import (
    create_schema,
    duplicate_schema,
    get_schema_detail,
    list_schemas,
    publish_schema_version,
)
from app.connectors import D1Client

router = APIRouter(prefix="/api/schemas", tags=["schemas"])


class CreateSchemaRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=500)


class FieldInput(BaseModel):
    field_name: str = Field(min_length=1, max_length=80)
    data_type: str = "string"
    is_required: bool = False
    is_unique: bool = False
    default_value: str | None = None
    validation_rules: dict[str, Any] = Field(default_factory=dict)
    aliases: list[str] = Field(default_factory=list)


class PublishVersionRequest(BaseModel):
    fields: list[FieldInput] = Field(min_length=1)


@router.get("")
async def get_schemas(
    d1: Annotated[D1Client, Depends(get_d1)],
    search: str | None = Query(default=None),
) -> dict[str, Any]:
    return {"schemas": await list_schemas(d1, search=search)}


@router.post("", status_code=status.HTTP_201_CREATED)
async def post_schema(
    payload: CreateSchemaRequest,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    return await create_schema(d1, payload.name, payload.description)


@router.get("/{schema_id}")
async def get_schema(
    schema_id: str,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    detail = await get_schema_detail(d1, schema_id)
    if not detail:
        raise HTTPException(status_code=404, detail=f"Schema '{schema_id}' not found.")
    return detail


@router.post("/{schema_id}/duplicate", status_code=status.HTTP_201_CREATED)
async def post_duplicate_schema(
    schema_id: str,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    copy = await duplicate_schema(d1, schema_id)
    if not copy:
        raise HTTPException(status_code=404, detail=f"Schema '{schema_id}' not found.")
    return copy


@router.post("/{schema_id}/versions", status_code=status.HTTP_201_CREATED)
async def post_schema_version(
    schema_id: str,
    payload: PublishVersionRequest,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    updated = await publish_schema_version(
        d1,
        schema_id,
        [f.model_dump() for f in payload.fields],
    )
    if not updated:
        raise HTTPException(status_code=404, detail=f"Schema '{schema_id}' not found.")
    return updated
