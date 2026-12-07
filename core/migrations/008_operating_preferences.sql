CREATE TABLE notification_preferences (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    reminders INTEGER NOT NULL CHECK (reminders IN (0,1)),
    quiet_start INTEGER CHECK (quiet_start BETWEEN 0 AND 1439),
    quiet_end INTEGER CHECK (quiet_end BETWEEN 0 AND 1439),
    CHECK ((quiet_start IS NULL) = (quiet_end IS NULL))
);
CREATE TABLE corridor_pilots (
    corridor_id TEXT PRIMARY KEY REFERENCES corridors(id) ON DELETE CASCADE,
    active INTEGER NOT NULL CHECK (active IN (0,1)),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

