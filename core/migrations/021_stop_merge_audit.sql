CREATE TABLE stop_merges (
    id INTEGER PRIMARY KEY,
    source_stop_id INTEGER NOT NULL REFERENCES campus_stops(id),
    target_stop_id INTEGER NOT NULL REFERENCES campus_stops(id),
    admin_id INTEGER NOT NULL REFERENCES users(id),
    source_name TEXT NOT NULL,
    target_name TEXT NOT NULL,
    merged_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (source_stop_id <> target_stop_id)
);
