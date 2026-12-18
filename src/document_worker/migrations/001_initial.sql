BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tasks(
 id TEXT PRIMARY KEY, owner TEXT NOT NULL, type TEXT NOT NULL, status TEXT NOT NULL,
 request_json TEXT NOT NULL, result_json TEXT, error_code TEXT, attempt_count INTEGER NOT NULL DEFAULT 0,
 max_attempts INTEGER NOT NULL, cancel_requested INTEGER NOT NULL DEFAULT 0,
 created_at REAL NOT NULL, updated_at REAL NOT NULL, started_at REAL, completed_at REAL, next_retry_at REAL
);
CREATE INDEX IF NOT EXISTS tasks_claim_idx ON tasks(status,next_retry_at,created_at);
CREATE TABLE IF NOT EXISTS task_items(
 id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
 position INTEGER NOT NULL, request_json TEXT NOT NULL, status TEXT NOT NULL,
 processing_stage TEXT, attempt_count INTEGER NOT NULL DEFAULT 0, max_attempts INTEGER NOT NULL,
 error_code TEXT, retryable INTEGER NOT NULL DEFAULT 0, next_retry_at REAL,
 document_id TEXT REFERENCES documents(id), result_json TEXT, checkpoint_json TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL,
 UNIQUE(task_id,position)
);
CREATE INDEX IF NOT EXISTS task_items_claim_idx ON task_items(task_id,status,next_retry_at,position);
CREATE TABLE IF NOT EXISTS documents(
 id TEXT PRIMARY KEY, source_url TEXT NOT NULL, filename TEXT NOT NULL, mime_type TEXT NOT NULL,
 size_bytes INTEGER NOT NULL, sha256 TEXT NOT NULL, destination TEXT NOT NULL, folder_id TEXT NOT NULL,
 drive_file_id TEXT NOT NULL, drive_file_url TEXT, metadata_json TEXT NOT NULL, page_count INTEGER NOT NULL,
 created_at REAL NOT NULL, updated_at REAL NOT NULL, UNIQUE(folder_id,sha256)
);
CREATE INDEX IF NOT EXISTS documents_filters_idx ON documents(destination,created_at);
CREATE TABLE IF NOT EXISTS idempotency_keys(
 owner TEXT NOT NULL, key TEXT NOT NULL, request_hash TEXT NOT NULL, task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
 item_id TEXT NOT NULL REFERENCES task_items(id) ON DELETE CASCADE,
 PRIMARY KEY(owner,key)
);
CREATE TABLE IF NOT EXISTS drive_reservations(
 folder_id TEXT NOT NULL, sha256 TEXT NOT NULL, file_id TEXT NOT NULL UNIQUE, created_at REAL NOT NULL,
 PRIMARY KEY(folder_id,sha256)
);
CREATE TABLE IF NOT EXISTS audit_events(
 id INTEGER PRIMARY KEY AUTOINCREMENT, task_id TEXT REFERENCES tasks(id) ON DELETE SET NULL,
 event TEXT NOT NULL, details_json TEXT NOT NULL, created_at REAL NOT NULL
);
INSERT OR IGNORE INTO schema_migrations VALUES(1, CAST(strftime('%s','now') AS REAL));
PRAGMA user_version=1;
COMMIT;
