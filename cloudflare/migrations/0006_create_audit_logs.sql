CREATE TABLE audit_logs (
    id TEXT PRIMARY KEY,
    import_job_id TEXT REFERENCES import_jobs(id),
    action TEXT NOT NULL,
    entity_type TEXT,
    entity_id TEXT,
    metadata TEXT DEFAULT '{}',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_audit_job
ON audit_logs(import_job_id);
