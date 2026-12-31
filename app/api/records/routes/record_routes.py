"""FastAPI routes for the Data Explorer (/api/records)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.api.common import get_d1
from app.api.records.functions.record_functions import (
    create_record,
    delete_records,
    list_records,
    update_record,
)
from app.connectors import D1Client

router = APIRouter(prefix="/api/records", tags=["records"])


class CreateRecordRequest(BaseModel):
    schema_id: str | None = None
    external_id: str = Field(min_length=1, max_length=120)
    data: dict[str, Any] = Field(default_factory=dict)


class UpdateRecordRequest(BaseModel):
    data: dict[str, Any] = Field(default_factory=dict)


class BulkDeleteRequest(BaseModel):
    ids: list[str] = Field(min_length=1)


@router.get("")
async def get_records(
    d1: Annotated[D1Client, Depends(get_d1)],
    schema_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> dict[str, Any]:
    return {
        "records": await list_records(
            d1,
            schema_id=schema_id,
            search=search,
            limit=limit,
        )
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def post_record(
    payload: CreateRecordRequest,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    return await create_record(
        d1,
        external_id=payload.external_id,
        data=payload.data,
        schema_id=payload.schema_id,
    )


@router.put("/{record_id}")
async def put_record(
    record_id: str,
    payload: UpdateRecordRequest,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    updated = await update_record(d1, record_id, payload.data)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Record '{record_id}' not found.")
    return updated


@router.post("/bulk-delete")
async def post_bulk_delete(
    payload: BulkDeleteRequest,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, int]:
    count = await delete_records(d1, payload.ids)
    return {"deleted": count}


@router.delete("/{record_id}")
async def remove_record(
    record_id: str,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, str]:
    count = await delete_records(d1, [record_id])
    if count == 0:
        raise HTTPException(status_code=404, detail=f"Record '{record_id}' not found.")
    return {"status": "deleted", "id": record_id}
