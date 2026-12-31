CREATE TABLE column_mappings (
    id TEXT PRIMARY KEY,
    import_job_id TEXT NOT NULL
        REFERENCES import_jobs(id),
    source_column TEXT NOT NULL,
    target_field_id TEXT
        REFERENCES schema_fields(id),
    confidence REAL CHECK (
        confidence BETWEEN 0 AND 1
    ),
    matching_method TEXT,
    approved INTEGER DEFAULT 0,
    transformation_rules TEXT DEFAULT '{}',
    UNIQUE(import_job_id, source_column)
);

CREATE TABLE mapping_templates (
    id TEXT PRIMARY KEY,
    schema_version_id TEXT NOT NULL
        REFERENCES schema_versions(id),
    name TEXT NOT NULL,
    mappings TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
