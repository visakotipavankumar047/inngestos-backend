CREATE TABLE import_records (
    id TEXT PRIMARY KEY,
    import_job_id TEXT NOT NULL
        REFERENCES import_jobs(id),
    row_number INTEGER NOT NULL,
    raw_data TEXT NOT NULL CHECK(json_valid(raw_data)),
    transformed_data TEXT,
    status TEXT DEFAULT 'pending',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(import_job_id, row_number)
);

CREATE TABLE imported_entities (
    id TEXT PRIMARY KEY,
    schema_id TEXT NOT NULL REFERENCES schemas(id),
    schema_version_id TEXT NOT NULL
        REFERENCES schema_versions(id),
    external_id TEXT NOT NULL,
    data TEXT NOT NULL CHECK(json_valid(data)),
    import_job_id TEXT REFERENCES import_jobs(id),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(schema_id, external_id)
);

CREATE INDEX idx_import_records_job
ON import_records(import_job_id, status);
