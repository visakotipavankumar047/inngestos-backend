"""FastAPI entrypoint for the IngestOS parsing, mapping, and validation service."""

from __future__ import annotations

import os
from typing import Annotated, Any

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.api import (
    activity_router,
    analytics_router,
    auth_router,
    dashboard_router,
    imports_router,
    records_router,
    schemas_router,
    settings_router,
    templates_router,
)
from app.connectors import (
    ConnectorConfigError,
    D1Client,
    D1Error,
    R2Connector,
    get_cloudflare_config,
)
from app.pipeline import parse_file_bytes, suggest_mappings, validate_and_transform

load_dotenv()

app = FastAPI(
    title="IngestOS Parser & Validation API",
    version="0.1.0",
    description="Excel/CSV/JSON parsing, DE/EN hybrid column mapping, validation, and remote Cloudflare D1/R2 connectors.",
)

allowed_origins = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGIN", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(activity_router)
app.include_router(analytics_router)
app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(imports_router)
app.include_router(records_router)
app.include_router(schemas_router)
app.include_router(settings_router)
app.include_router(templates_router)


class TargetField(BaseModel):
    field_name: str
    data_type: str = "string"
    is_required: bool = False
    is_unique: bool = False
    default_value: Any | None = None
    aliases: list[str] = Field(default_factory=list)


class MapRequest(BaseModel):
    source_columns: list[str]
    target_fields: list[TargetField]


class ValidateRequest(BaseModel):
    rows: list[dict[str, Any]]
    mappings: dict[str, str]
    schema_fields: list[TargetField]


@app.get("/health")
def health() -> dict[str, Any]:
    cfg = get_cloudflare_config()
    return {
        "status": "ok",
        "service": "ingestos-parser",
        "connectors": {
            "d1_remote_configured": cfg.d1_configured,
            "r2": R2Connector(cfg).status(),
        },
    }


@app.get("/db/health")
async def db_health() -> dict[str, Any]:
    try:
        return await D1Client().health_check()
    except ConnectorConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except D1Error as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/parse")
async def parse_upload(
    file: Annotated[UploadFile, File()],
    sheet_name: Annotated[str | None, Form()] = None,
) -> dict[str, Any]:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    content = await file.read()
    try:
        return parse_file_bytes(file.filename, content, sheet_name=sheet_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/map")
def map_columns(payload: MapRequest) -> dict[str, Any]:
    suggestions = suggest_mappings(
        payload.source_columns,
        [f.model_dump() for f in payload.target_fields],
    )
    return {"suggestions": suggestions}


@app.post("/validate")
def validate_rows(payload: ValidateRequest) -> dict[str, Any]:
    return validate_and_transform(
        payload.rows,
        payload.mappings,
        [f.model_dump() for f in payload.schema_fields],
    )
