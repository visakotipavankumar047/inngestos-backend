"""Reusable D1 persistence and pipeline helpers for the Imports API."""

from __future__ import annotations

import csv
import io
import json
import time
import uuid
from typing import Any

from fastapi import HTTPException

from app.api.common import run_d1_query
from app.connectors import ConnectorConfigError, D1Client, D1Error, R2Connector
from app.pipeline import suggest_mappings, validate_and_transform


async def _exec_batch(
    d1: D1Client,
    statements: list[tuple[str, list[Any] | None]],
) -> None:
    if not statements:
        return
    try:
        await d1.query_batch(statements)
    except ConnectorConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except D1Error as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


async def list_imports(
    d1: D1Client,
    status: str | None = None,
    search: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if status and status != "all":
        clauses.append("j.status = ?")
        params.append(status)
    if search and search.strip():
        q = f"%{search.strip().lower()}%"
        clauses.append("(LOWER(j.id) LIKE ? OR LOWER(j.file_name) LIKE ? OR LOWER(COALESCE(s.name, '')) LIKE ?)")
        params.extend([q, q, q])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    rows = await run_d1_query(
        d1,
        "SELECT j.id, j.file_name, j.file_type, j.status, j.import_mode, "
        "j.total_rows, j.valid_rows, j.failed_rows, j.inserted_rows, j.updated_rows, "
        "j.processing_time_ms, j.storage_key, j.created_at, j.completed_at, "
        "s.name AS schema_name, sv.version AS schema_version "
        "FROM import_jobs j "
        "LEFT JOIN schema_versions sv ON sv.id = j.schema_version_id "
        "LEFT JOIN schemas s ON s.id = sv.schema_id "
        f"{where_sql} "
        "ORDER BY j.created_at DESC LIMIT ?;",
        params,
    )
    return [
        {
            "id": str(r.get("id") or ""),
            "file_name": str(r.get("file_name") or ""),
            "file_type": str(r.get("file_type") or "").upper(),
            "target_schema": (
                f"{r['schema_name']} v{r['schema_version']}"
                if r.get("schema_name")
                else "Unassigned"
            ),
            "import_mode": str(r.get("import_mode") or "upsert"),
            "total_records": int(r.get("total_rows") or 0),
            "successful_records": int(r.get("valid_rows") or 0),
            "failed_records": int(r.get("failed_rows") or 0),
            "inserted_records": int(r.get("inserted_rows") or 0),
            "updated_records": int(r.get("updated_rows") or 0),
            "status": str(r.get("status") or "pending"),
            "processing_ms": int(r.get("processing_time_ms") or 0),
            "storage_key": r.get("storage_key"),
            "created_at": str(r.get("created_at") or ""),
            "completed_at": r.get("completed_at"),
        }
        for r in rows
    ]


async def get_schema_fields_for_version(
    d1: D1Client,
    schema_version_id: str,
) -> list[dict[str, Any]]:
    rows = await run_d1_query(
        d1,
        "SELECT id, field_name, data_type, is_required, is_unique, default_value, aliases "
        "FROM schema_fields WHERE schema_version_id = ? ORDER BY field_name ASC;",
        [schema_version_id],
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        try:
            aliases = json.loads(str(r.get("aliases") or "[]"))
        except ValueError:
            aliases = []
        out.append(
            {
                "id": str(r["id"]),
                "field_name": str(r["field_name"]),
                "data_type": str(r["data_type"]),
                "is_required": bool(r.get("is_required")),
                "is_unique": bool(r.get("is_unique")),
                "default_value": r.get("default_value"),
                "aliases": aliases if isinstance(aliases, list) else [],
            }
        )
    return out


async def resolve_schema_version(
    d1: D1Client,
    schema_version_id: str | None,
) -> tuple[str, str]:
    """Return (schema_id, schema_version_id) from D1, creating a default if none exist."""
    if schema_version_id:
        rows = await run_d1_query(
            d1,
            "SELECT id, schema_id FROM schema_versions WHERE id = ? LIMIT 1;",
            [schema_version_id],
        )
        if rows:
            return str(rows[0]["schema_id"]), str(rows[0]["id"])
        raise HTTPException(status_code=404, detail="The selected schema version no longer exists.")

    existing = await run_d1_query(
        d1,
        "SELECT id, schema_id FROM schema_versions ORDER BY created_at ASC LIMIT 1;",
    )
    if existing:
        return str(existing[0]["schema_id"]), str(existing[0]["id"])

    # Bootstrap an initial Subcontractors schema on a brand-new empty D1 database
    schema_id = f"sch_{uuid.uuid4().hex[:8]}"
    ver_id = f"sv_{uuid.uuid4().hex[:8]}"
    await run_d1_query(
        d1,
        "INSERT INTO schemas (id, name, description) VALUES (?, ?, ?);",
        [schema_id, "Subcontractors", "Default reusable subcontractor schema."],
    )
    await run_d1_query(
        d1,
        "INSERT INTO schema_versions (id, schema_id, version) VALUES (?, ?, 1);",
        [ver_id, schema_id],
    )
    default_fields = [
        ("external_id", "string", 0, 1, '["id","steuer_id","tax_id"]'),
        ("company_name", "string", 1, 0, '["firmenname","firma","company"]'),
        ("contact_person", "string", 1, 0, '["ansprechpartner","contact"]'),
        ("email", "email", 1, 1, '["e-mail","mail"]'),
        ("employee_count", "integer", 0, 0, '["mitarbeiteranzahl","staff"]'),
        ("trade_category", "string", 0, 0, '["gewerk","trade"]'),
        ("certification_expiry", "date", 0, 0, '["zertifikat_ablauf","ablaufdatum"]'),
    ]
    for fname, dtype, req, uniq, aliases in default_fields:
        await run_d1_query(
            d1,
            "INSERT INTO schema_fields "
            "(id, schema_version_id, field_name, data_type, is_required, is_unique, aliases) "
            "VALUES (?, ?, ?, ?, ?, ?, ?);",
            [f"sf_{uuid.uuid4().hex[:8]}", ver_id, fname, dtype, req, uniq, aliases],
        )
    return schema_id, ver_id


async def create_import_job_from_parsed(
    d1: D1Client,
    parsed: dict[str, Any],
    size_bytes: int,
    import_mode: str,
    schema_version_id: str | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    _, resolved_ver_id = await resolve_schema_version(d1, schema_version_id)
    target_fields = await get_schema_fields_for_version(d1, resolved_ver_id)
    field_id_by_name = {f["field_name"]: f["id"] for f in target_fields}

    job_id = f"IMP-{uuid.uuid4().hex[:6].upper()}"
    bucket = R2Connector().status()["bucket"]
    storage_key = f"imports/{job_id}/{parsed['file_name']}"

    batch: list[tuple[str, list[Any] | None]] = [
        (
            ("INSERT INTO import_jobs "
            "(id, schema_version_id, file_name, file_type, storage_key, status, import_mode, total_rows) "
            "VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)"),
            [
                job_id,
                resolved_ver_id,
                parsed["file_name"],
                parsed["file_type"],
                storage_key,
                import_mode,
                int(parsed["total_rows"]),
            ],
        ),
        (
            ("INSERT INTO r2_objects (id, bucket_name, object_key, file_name, size_bytes, purpose, import_job_id) "
            "VALUES (?, ?, ?, ?, ?, 'import_source', ?)"),
            [f"r2_{uuid.uuid4().hex[:8]}", str(bucket), storage_key, parsed["file_name"], size_bytes, job_id],
        ),
    ]

    suggestions = suggest_mappings(parsed["headers"], target_fields)
    for sug in suggestions:
        target_name = sug.get("target_field")
        batch.append(
            (
                ("INSERT INTO column_mappings "
                "(id, import_job_id, source_column, target_field_id, confidence, matching_method, approved) "
                "VALUES (?, ?, ?, ?, ?, ?, 0)"),
                [
                    f"cm_{uuid.uuid4().hex[:8]}",
                    job_id,
                    sug["source_column"],
                    field_id_by_name.get(target_name) if target_name else None,
                    float(sug["confidence"]),
                    str(sug["matching_method"]),
                ],
            )
        )

    for row_num, raw_row in enumerate(parsed["rows"], start=1):
        batch.append(
            (
                ("INSERT INTO import_records (id, import_job_id, row_number, raw_data, status) "
                "VALUES (?, ?, ?, ?, 'pending')"),
                [f"ir_{uuid.uuid4().hex[:8]}", job_id, row_num, json.dumps(raw_row)],
            )
        )

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    batch.append(
        (
            ("INSERT INTO audit_logs (id, import_job_id, action, entity_type, entity_id, metadata) "
            "VALUES (?, ?, 'file.uploaded', 'import', ?, ?)"),
            [
                f"aud_{uuid.uuid4().hex[:8]}",
                job_id,
                job_id,
                json.dumps({"file_name": parsed["file_name"], "rows": parsed["total_rows"], "ms": elapsed_ms}),
            ],
        )
    )
    await _exec_batch(d1, batch)
    return {
        "id": job_id,
        "schema_version_id": resolved_ver_id,
        "file_name": parsed["file_name"],
        "file_type": parsed["file_type"].upper(),
        "total_rows": parsed["total_rows"],
        "headers": parsed["headers"],
        "sheets": parsed["sheets"],
        "active_sheet": parsed["active_sheet"],
        "suggestions": suggestions,
        "preview": parsed["preview"],
    }


async def get_import_detail(d1: D1Client, job_id: str) -> dict[str, Any] | None:
    jobs = await run_d1_query(
        d1,
        "SELECT j.*, s.name AS schema_name, s.id AS schema_id, sv.version AS schema_version "
        "FROM import_jobs j "
        "LEFT JOIN schema_versions sv ON sv.id = j.schema_version_id "
        "LEFT JOIN schemas s ON s.id = sv.schema_id "
        "WHERE j.id = ? LIMIT 1;",
        [job_id],
    )
    if not jobs:
        return None
    job = jobs[0]
    mappings = await run_d1_query(
        d1,
        "SELECT cm.id, cm.source_column, cm.target_field_id, sf.field_name AS target_field, "
        "cm.confidence, cm.matching_method, cm.approved "
        "FROM column_mappings cm "
        "LEFT JOIN schema_fields sf ON sf.id = cm.target_field_id "
        "WHERE cm.import_job_id = ? ORDER BY cm.source_column ASC;",
        [job_id],
    )
    records = await run_d1_query(
        d1,
        "SELECT id, row_number, raw_data, transformed_data, status "
        "FROM import_records WHERE import_job_id = ? ORDER BY row_number ASC LIMIT 200;",
        [job_id],
    )
    errors = await run_d1_query(
        d1,
        "SELECT ve.id, ir.row_number, ve.field_name, ve.error_code, ve.error_message, ve.original_value "
        "FROM validation_errors ve "
        "JOIN import_records ir ON ir.id = ve.import_record_id "
        "WHERE ir.import_job_id = ? ORDER BY ir.row_number ASC;",
        [job_id],
    )
    logs = await run_d1_query(
        d1,
        "SELECT id, action, entity_type, entity_id, metadata, created_at "
        "FROM audit_logs WHERE import_job_id = ? ORDER BY created_at DESC LIMIT 100;",
        [job_id],
    )
    return {
        "job": {
            "id": str(job["id"]),
            "file_name": str(job["file_name"]),
            "file_type": str(job["file_type"]).upper(),
            "storage_key": job.get("storage_key"),
            "status": str(job["status"]),
            "import_mode": str(job.get("import_mode") or "upsert"),
            "schema_id": job.get("schema_id"),
            "schema_version_id": job.get("schema_version_id"),
            "target_schema": (
                f"{job['schema_name']} v{job['schema_version']}"
                if job.get("schema_name")
                else "Unassigned"
            ),
            "total_records": int(job.get("total_rows") or 0),
            "successful_records": int(job.get("valid_rows") or 0),
            "failed_records": int(job.get("failed_rows") or 0),
            "inserted_records": int(job.get("inserted_rows") or 0),
            "updated_records": int(job.get("updated_rows") or 0),
            "processing_ms": int(job.get("processing_time_ms") or 0),
            "created_at": str(job.get("created_at") or ""),
            "completed_at": job.get("completed_at"),
        },
        "target_fields": await get_schema_fields_for_version(d1, job["schema_version_id"]),
        "mappings": mappings,
        "records": [
            {
                "id": str(r["id"]),
                "row_number": int(r["row_number"]),
                "status": str(r.get("status") or "pending"),
                "raw_data": json.loads(str(r["raw_data"])) if r.get("raw_data") else {},
                "transformed_data": (
                    json.loads(str(r["transformed_data"])) if r.get("transformed_data") else {}
                ),
            }
            for r in records
        ],
        "errors": errors,
        "logs": logs,
    }


async def save_job_mappings(
    d1: D1Client,
    job_id: str,
    mappings: dict[str, str],
) -> None:
    detail = await get_import_detail(d1, job_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Import job not found.")
    field_id_by_name = {f["field_name"]: f["id"] for f in detail["target_fields"]}
    source_columns = {m["source_column"] for m in detail["mappings"]}
    effective_mappings = {m["source_column"]: m["target_field"] for m in detail["mappings"]}
    effective_mappings.update(mappings)
    targets = [target for target in effective_mappings.values() if target]
    if mappings.keys() - source_columns or set(targets) - field_id_by_name.keys():
        raise HTTPException(
            status_code=422, detail="A source column or target field does not exist."
        )
    if len(targets) != len(set(targets)):
        raise HTTPException(
            status_code=422, detail="Map each target field to at most one source column."
        )

    audit_id = f"aud_{uuid.uuid4().hex}"
    guard = "EXISTS (SELECT 1 FROM audit_logs WHERE id = ?)"
    batch = [
        (
            (
                "INSERT INTO audit_logs (id, import_job_id, action, entity_type, entity_id, metadata) "
                "SELECT ?, id, 'mapping.approved', 'mapping', id, ? FROM import_jobs "
                "WHERE id = ? AND completed_at IS NULL;"
            ),
            [audit_id, json.dumps({"count": len(mappings)}), job_id],
        ),
        (
            (
                "UPDATE import_jobs SET status = 'pending', valid_rows = 0, failed_rows = 0 "
                f"WHERE id = ? AND {guard};"
            ),
            [job_id, audit_id],
        ),
    ]
    for src_col, target_name in mappings.items():
        batch.append(
            (
                (
                    "UPDATE column_mappings SET target_field_id = ?, approved = 1, matching_method = 'manual' "
                    f"WHERE import_job_id = ? AND source_column = ? AND {guard};"
                ),
                [field_id_by_name.get(target_name), job_id, src_col, audit_id],
            )
        )
    await _exec_batch(d1, batch)
    if not await run_d1_query(d1, "SELECT id FROM audit_logs WHERE id = ?;", [audit_id]):
        raise HTTPException(status_code=409, detail="This import has already been committed.")


async def validate_job(d1: D1Client, job_id: str) -> dict[str, Any] | None:
    revision_sql = (
        "SELECT id FROM audit_logs WHERE import_job_id = ? AND action = 'mapping.approved' "
        "ORDER BY rowid DESC LIMIT 1"
    )
    revisions = await run_d1_query(d1, revision_sql, [job_id])
    revision = revisions[0]["id"] if revisions else None
    detail = await get_import_detail(d1, job_id)
    if not detail:
        return None
    if detail["job"]["completed_at"]:
        raise HTTPException(status_code=409, detail="This import has already been committed.")
    mapping_dict = {
        m["source_column"]: m["target_field"] for m in detail["mappings"] if m["target_field"]
    }
    records = await run_d1_query(
        d1,
        "SELECT id, raw_data FROM import_records WHERE import_job_id = ? ORDER BY row_number;",
        [job_id],
    )
    result = validate_and_transform(
        [json.loads(row["raw_data"]) for row in records], mapping_dict, detail["target_fields"]
    )

    audit_id = f"aud_{uuid.uuid4().hex}"
    guard = "EXISTS (SELECT 1 FROM audit_logs WHERE id = ?)"
    batch = [
        (
            (
                "INSERT INTO audit_logs (id, import_job_id, action, entity_type, entity_id) "
                "SELECT ?, id, 'import.validated', 'import', id FROM import_jobs "
                f"WHERE id = ? AND completed_at IS NULL AND ({revision_sql}) IS ?;"
            ),
            [audit_id, job_id, job_id, revision],
        ),
        (
            (
                "DELETE FROM validation_errors WHERE import_record_id IN "
                f"(SELECT id FROM import_records WHERE import_job_id = ?) AND {guard};"
            ),
            [job_id, audit_id],
        ),
    ]
    for row, record in zip(records, result["records"], strict=True):
        batch.append(
            (
                f"UPDATE import_records SET transformed_data = ?, status = ? WHERE id = ? AND {guard};",
                [json.dumps(record["transformed_data"]), record["status"], row["id"], audit_id],
            )
        )
        for error in record["errors"]:
            batch.append(
                (
                    (
                        "INSERT INTO validation_errors "
                        "(id, import_record_id, field_name, error_code, error_message, original_value) "
                        f"SELECT ?, ?, ?, ?, ?, ? WHERE {guard};"
                    ),
                    [
                        f"ve_{uuid.uuid4().hex}",
                        row["id"],
                        error["field_name"],
                        error["error_code"],
                        error["error_message"],
                        error["original_value"],
                        audit_id,
                    ],
                )
            )
    batch.append(
        (
            (
                "UPDATE import_jobs SET valid_rows = ?, failed_rows = ?, status = ? "
                f"WHERE id = ? AND {guard};"
            ),
            [
                result["valid_rows"],
                result["failed_rows"],
                "review" if result["failed_rows"] else "validated",
                job_id,
                audit_id,
            ],
        )
    )
    await _exec_batch(d1, batch)
    if not await run_d1_query(d1, "SELECT id FROM audit_logs WHERE id = ?;", [audit_id]):
        raise HTTPException(
            status_code=409,
            detail="The import changed during validation. Reload the job and try again.",
        )
    return result


async def commit_job(
    d1: D1Client,
    job_id: str,
    exclude_invalid: bool = True,
) -> dict[str, Any] | None:
    started = time.time()
    # The audit row gates every write in this batch, including concurrent commit retries.
    audit_id = f"aud_{uuid.uuid4().hex}"
    candidates = """
        WITH source AS (
            SELECT r.id, r.transformed_data, r.row_number, j.import_mode, j.schema_version_id, v.schema_id,
                   COALESCE(NULLIF(CAST(json_extract(r.transformed_data, '$.external_id') AS TEXT), ''),
                            NULLIF(CAST(json_extract(r.transformed_data, '$.email') AS TEXT), ''),
                            j.id || '-' || r.row_number) AS external_id
            FROM import_records r
            JOIN import_jobs j ON j.id = r.import_job_id
            JOIN schema_versions v ON v.id = j.schema_version_id
            WHERE j.id = ? AND r.status = 'valid'
              AND EXISTS (SELECT 1 FROM audit_logs WHERE id = ?)
        ),
        eligible AS (
            SELECT source.*, e.id AS existing_id,
                   ROW_NUMBER() OVER (PARTITION BY source.external_id ORDER BY source.row_number) AS occurrence
            FROM source
            LEFT JOIN imported_entities e ON e.schema_id = source.schema_id AND e.external_id = source.external_id
            WHERE (e.id IS NULL AND source.import_mode <> 'update')
               OR (e.id IS NOT NULL AND source.import_mode <> 'insert')
        )
    """
    await _exec_batch(
        d1,
        [
            (
                (
                    "INSERT INTO audit_logs (id, import_job_id, action, entity_type, entity_id) "
                    "SELECT ?, id, 'import.completed', 'import', id FROM import_jobs "
                    "WHERE id = ? AND completed_at IS NULL AND status IN ('validated', 'review') "
                    "AND valid_rows > 0 AND valid_rows + failed_rows = total_rows AND (? OR failed_rows = 0);"
                ),
                [audit_id, job_id, exclude_invalid],
            ),
            (
                candidates
                + """
            UPDATE import_jobs SET
                inserted_rows = (SELECT COUNT(*) FROM eligible WHERE occurrence = 1 AND existing_id IS NULL),
                updated_rows = (SELECT COUNT(*) FROM eligible WHERE occurrence = 1 AND existing_id IS NOT NULL)
            WHERE id = ? AND EXISTS (SELECT 1 FROM audit_logs WHERE id = ?);
            """,
                [job_id, audit_id, job_id, audit_id],
            ),
            (
                candidates
                + """
            INSERT INTO imported_entities (id, schema_id, schema_version_id, external_id, data, import_job_id)
            SELECT 'ent_' || id, schema_id, schema_version_id, external_id, transformed_data, ?
            FROM eligible WHERE occurrence = 1
            ON CONFLICT (schema_id, external_id) DO UPDATE SET
                data = excluded.data, schema_version_id = excluded.schema_version_id,
                import_job_id = excluded.import_job_id, updated_at = CURRENT_TIMESTAMP;
            """,
                [job_id, audit_id, job_id],
            ),
            (
                (
                    "UPDATE import_jobs SET status = CASE WHEN inserted_rows + updated_rows = total_rows "
                    "THEN 'completed' ELSE 'partial' END, completed_at = CURRENT_TIMESTAMP, "
                    "processing_time_ms = MAX(0, CAST((julianday('now') - julianday(?, 'unixepoch')) * 86400000 AS INTEGER)) "
                    "WHERE id = ? AND EXISTS (SELECT 1 FROM audit_logs WHERE id = ?);"
                ),
                [started, job_id, audit_id],
            ),
            (
                (
                    "UPDATE audit_logs SET metadata = (SELECT json_object("
                    "'status', status, 'inserted', inserted_rows, 'updated', updated_rows) "
                    "FROM import_jobs WHERE id = ?) WHERE id = ?;"
                ),
                [job_id, audit_id],
            ),
        ],
    )
    jobs = await run_d1_query(
        d1,
        "SELECT status, completed_at, total_rows, valid_rows, failed_rows, inserted_rows, "
        "updated_rows, processing_time_ms FROM import_jobs WHERE id = ?;",
        [job_id],
    )
    if not jobs:
        return None
    job = jobs[0]
    if not job["completed_at"]:
        if (
            job["status"] not in ("review", "validated")
            or job["valid_rows"] + job["failed_rows"] != job["total_rows"]
        ):
            message = "Validate all rows before committing this import."
        elif not job["valid_rows"]:
            message = "No valid rows are available to import."
        else:
            message = f"{job['failed_rows']} invalid rows must be fixed or excluded before commit."
        return {"status": "blocked", "message": message}
    return {
        "status": job["status"],
        "inserted_records": job["inserted_rows"],
        "updated_records": job["updated_rows"],
        "skipped_records": job["total_rows"] - job["inserted_rows"] - job["updated_rows"],
        "processing_ms": job["processing_time_ms"] or 0,
    }


def errors_to_csv(errors: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["row_number", "field_name", "error_code", "error_message", "original_value"])
    for err in errors:
        writer.writerow(
            [
                err.get("row_number", ""),
                err.get("field_name") or "",
                err.get("error_code", ""),
                err.get("error_message", ""),
                err.get("original_value", ""),
            ]
        )
    return buf.getvalue()
