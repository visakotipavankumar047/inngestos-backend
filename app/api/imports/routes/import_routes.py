"""FastAPI routes for the full IngestOS import lifecycle backed by remote D1."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from app.api.common import get_d1
from app.api.imports.functions.import_functions import (
    commit_job,
    create_import_job_from_parsed,
    errors_to_csv,
    get_import_detail,
    list_imports,
    save_job_mappings,
    validate_job,
)
from app.connectors import D1Client
from app.pipeline import MAX_FILE_BYTES, parse_file_bytes

router = APIRouter(prefix="/api/imports", tags=["imports"])


class SaveMappingsRequest(BaseModel):
    mappings: dict[str, str]


class CommitImportRequest(BaseModel):
    exclude_invalid: bool = True


@router.get("")
async def get_imports(
    d1: Annotated[D1Client, Depends(get_d1)],
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    return {"imports": await list_imports(d1, status=status, search=search, limit=limit)}


@router.post("/upload", status_code=201)
async def upload_import(
    d1: Annotated[D1Client, Depends(get_d1)],
    file: Annotated[UploadFile, File()],
    import_mode: Annotated[Literal["upsert", "insert", "update"], Form()] = "upsert",
    schema_version_id: Annotated[str | None, Form()] = None,
    sheet_name: Annotated[str | None, Form()] = None,
) -> dict[str, Any]:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    content = await file.read(MAX_FILE_BYTES + 1)
    try:
        parsed = parse_file_bytes(file.filename, content, sheet_name=sheet_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return await create_import_job_from_parsed(
        d1,
        parsed=parsed,
        size_bytes=len(content),
        import_mode=import_mode,
        schema_version_id=schema_version_id,
    )


@router.get("/{job_id}")
async def get_import(
    job_id: str,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    detail = await get_import_detail(d1, job_id)
    if not detail:
        raise HTTPException(status_code=404, detail=f"Import job '{job_id}' not found.")
    return detail


@router.post("/{job_id}/mappings")
async def update_mappings(
    job_id: str,
    payload: SaveMappingsRequest,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    await save_job_mappings(d1, job_id, payload.mappings)
    return {"status": "saved", "job_id": job_id}


@router.post("/{job_id}/validate")
async def run_validation(
    job_id: str,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    res = await validate_job(d1, job_id)
    if res is None:
        raise HTTPException(status_code=404, detail=f"Import job '{job_id}' not found.")
    return res


@router.post("/{job_id}/commit")
async def run_commit(
    job_id: str,
    payload: CommitImportRequest,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> dict[str, Any]:
    res = await commit_job(d1, job_id, exclude_invalid=payload.exclude_invalid)
    if res is None:
        raise HTTPException(status_code=404, detail=f"Import job '{job_id}' not found.")
    if res["status"] == "blocked":
        raise HTTPException(status_code=409, detail=res["message"])
    return res


@router.get("/{job_id}/errors/export", response_class=PlainTextResponse)
async def export_errors(
    job_id: str,
    d1: Annotated[D1Client, Depends(get_d1)],
) -> PlainTextResponse:
    detail = await get_import_detail(d1, job_id)
    if not detail:
        raise HTTPException(status_code=404, detail=f"Import job '{job_id}' not found.")
    csv_text = errors_to_csv(detail["errors"])
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{job_id}-errors.csv"'},
    )
