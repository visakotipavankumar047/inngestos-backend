CREATE TABLE schemas (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE schema_versions (
    id TEXT PRIMARY KEY,
    schema_id TEXT NOT NULL REFERENCES schemas(id),
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(schema_id, version)
);

CREATE TABLE schema_fields (
    id TEXT PRIMARY KEY,
    schema_version_id TEXT NOT NULL
        REFERENCES schema_versions(id),
    field_name TEXT NOT NULL,
    data_type TEXT NOT NULL,
    is_required INTEGER NOT NULL DEFAULT 0,
    is_unique INTEGER NOT NULL DEFAULT 0,
    default_value TEXT,
    validation_rules TEXT DEFAULT '{}',
    aliases TEXT DEFAULT '[]',
    UNIQUE(schema_version_id, field_name)
);
