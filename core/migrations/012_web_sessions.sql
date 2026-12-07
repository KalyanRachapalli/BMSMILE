CREATE TABLE web_sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    epoch INTEGER NOT NULL,
    expires INTEGER NOT NULL
);
CREATE INDEX web_sessions_expires ON web_sessions(expires);
CREATE TABLE web_membership_proofs (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    identity_id TEXT NOT NULL REFERENCES campus_roster(identity_id) ON DELETE CASCADE,
    confirmed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

