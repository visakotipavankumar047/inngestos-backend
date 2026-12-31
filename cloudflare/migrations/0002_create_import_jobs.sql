CREATE TABLE import_jobs (
    id TEXT PRIMARY KEY,
    schema_version_id TEXT NOT NULL
        REFERENCES schema_versions(id),
    file_name TEXT NOT NULL,
    file_type TEXT NOT NULL,
    storage_key TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    import_mode TEXT NOT NULL DEFAULT 'upsert',
    total_rows INTEGER NOT NULL DEFAULT 0,
    valid_rows INTEGER NOT NULL DEFAULT 0,
    failed_rows INTEGER NOT NULL DEFAULT 0,
    inserted_rows INTEGER NOT NULL DEFAULT 0,
    updated_rows INTEGER NOT NULL DEFAULT 0,
    processing_time_ms INTEGER,
    idempotency_key TEXT UNIQUE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    completed_at TEXT
);

CREATE INDEX idx_import_jobs_status
ON import_jobs(status);
