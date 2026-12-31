"""FastAPI routes for reusable column mapping templates."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.api.common import get_d1
from app.api.templates.functions.template_functions import (
    create_template,
    delete_template,
    duplicate_template,
    list_templates,
    update_template,
)
from app.connectors import D1Client

router = APIRouter(prefix="/api/templates", tags=["templates"])


class TemplatePayload(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    mappings: dict[str, str] = Field(default_factory=dict)
    schema_version_id: str | None = None


@router.get("")
async def get_templates(
    d1: Annotated[D1Client, Depends(get_d1)],
    search: str | None = Query(default=None),
) -> dict[str, Any]:
    return {"templates": await list_templates(d1, search=search)}


@router.post("", status_code=status.HTTP_201_CREATED)
async def post_template(
    payload: TemplatePayload,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    return await create_template(
        d1,
        name=payload.name,
        mappings=payload.mappings,
        schema_version_id=payload.schema_version_id,
    )


@router.put("/{template_id}")
async def put_template(
    template_id: str,
    payload: TemplatePayload,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    updated = await update_template(d1, template_id, payload.name, payload.mappings)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Template '{template_id}' not found.")
    return updated


@router.post("/{template_id}/duplicate", status_code=status.HTTP_201_CREATED)
async def post_duplicate_template(
    template_id: str,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    copy = await duplicate_template(d1, template_id)
    if not copy:
        raise HTTPException(status_code=404, detail=f"Template '{template_id}' not found.")
    return copy


@router.delete("/{template_id}")
async def remove_template(
    template_id: str,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, str]:
    deleted = await delete_template(d1, template_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Template '{template_id}' not found.")
    return {"status": "deleted", "id": template_id}
