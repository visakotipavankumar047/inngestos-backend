CREATE TABLE r2_objects (
    id TEXT PRIMARY KEY,
    bucket_name TEXT NOT NULL DEFAULT 'ingestos-uploads',
    object_key TEXT NOT NULL UNIQUE,
    file_name TEXT NOT NULL,
    content_type TEXT,
    size_bytes INTEGER NOT NULL DEFAULT 0,
    sha256 TEXT,
    purpose TEXT NOT NULL DEFAULT 'import_source',
    import_job_id TEXT REFERENCES import_jobs(id),
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_r2_objects_job
ON r2_objects(import_job_id);
