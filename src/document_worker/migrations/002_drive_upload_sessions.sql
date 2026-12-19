BEGIN IMMEDIATE;
ALTER TABLE drive_reservations ADD COLUMN session_url TEXT;
CREATE INDEX documents_folder_created_idx ON documents(folder_id,created_at);
INSERT INTO schema_migrations VALUES(2, CAST(strftime('%s','now') AS REAL));
PRAGMA user_version=2;
COMMIT;
