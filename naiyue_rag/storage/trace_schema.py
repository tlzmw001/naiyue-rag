"""SQLite trace schema version 1, defined in Spec0070."""

SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE tasks (
    task_id TEXT PRIMARY KEY NOT NULL, owner_run TEXT NOT NULL,
    upstream_run_id TEXT, upstream_call_id TEXT,
    created_us INTEGER NOT NULL, last_activity_us INTEGER NOT NULL,
    finished_us INTEGER, expires_us INTEGER,
    retention_days_snapshot INTEGER NOT NULL CHECK (retention_days_snapshot > 0),
    run_status TEXT NOT NULL CHECK (run_status IN
        ('running','completed','failed','cancelled','timed_out','interrupted')),
    archive_status TEXT NOT NULL CHECK (archive_status IN ('recording','complete','partial')),
    revision INTEGER, bundle_id TEXT, summary_json TEXT NOT NULL DEFAULT '{}',
    CHECK ((run_status = 'running' AND finished_us IS NULL AND expires_us IS NULL
              AND archive_status <> 'complete')
        OR (run_status <> 'running' AND finished_us IS NOT NULL
              AND expires_us IS NOT NULL AND archive_status <> 'recording'
              AND expires_us = finished_us + retention_days_snapshot * 86400000000))
);
CREATE INDEX tasks_recent ON tasks(created_us DESC, task_id DESC);
CREATE INDEX tasks_expiry ON tasks(expires_us, task_id) WHERE expires_us IS NOT NULL;
CREATE INDEX tasks_upstream ON tasks(upstream_run_id, upstream_call_id);

CREATE TABLE events (
    task_id TEXT NOT NULL REFERENCES tasks(task_id) ON DELETE CASCADE,
    event_id TEXT NOT NULL, seq INTEGER NOT NULL CHECK (seq > 0),
    parent_id TEXT, kind TEXT NOT NULL, state TEXT NOT NULL,
    occurred_us INTEGER NOT NULL, data_json TEXT NOT NULL DEFAULT '{}',
    batch_digest TEXT NOT NULL, PRIMARY KEY(task_id, event_id), UNIQUE(task_id, seq),
    FOREIGN KEY(task_id, parent_id) REFERENCES events(task_id, event_id) ON DELETE CASCADE
);
CREATE INDEX events_parent ON events(task_id, parent_id, seq);

CREATE TABLE candidates (
    task_id TEXT NOT NULL, stage_event_id TEXT NOT NULL, rank INTEGER NOT NULL CHECK (rank > 0),
    document_id TEXT NOT NULL, chunk_id TEXT NOT NULL, source_path TEXT NOT NULL,
    source_sha256 TEXT NOT NULL, location_json TEXT NOT NULL, scores_json TEXT NOT NULL,
    PRIMARY KEY(task_id, stage_event_id, rank),
    FOREIGN KEY(task_id, stage_event_id) REFERENCES events(task_id, event_id) ON DELETE CASCADE
);
CREATE INDEX candidates_chunk ON candidates(task_id, chunk_id, stage_event_id);

CREATE TABLE payloads (
    digest TEXT PRIMARY KEY NOT NULL, format TEXT NOT NULL, byte_count INTEGER NOT NULL,
    content BLOB NOT NULL CHECK (byte_count = length(content))
);
CREATE TABLE payload_refs (
    task_id TEXT NOT NULL, event_id TEXT NOT NULL, role TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK (ordinal > 0),
    digest TEXT NOT NULL REFERENCES payloads(digest),
    PRIMARY KEY(task_id, event_id, role, ordinal),
    FOREIGN KEY(task_id, event_id) REFERENCES events(task_id, event_id) ON DELETE CASCADE
);
CREATE INDEX refs_digest ON payload_refs(digest);
PRAGMA user_version = 1;
"""
