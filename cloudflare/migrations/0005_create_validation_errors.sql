CREATE TABLE validation_errors (
    id TEXT PRIMARY KEY,
    import_record_id TEXT NOT NULL
        REFERENCES import_records(id),
    field_name TEXT,
    error_code TEXT NOT NULL,
    error_message TEXT NOT NULL,
    original_value TEXT,
    severity TEXT DEFAULT 'error',
    resolved INTEGER DEFAULT 0,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_validation_record
ON validation_errors(import_record_id);
