CREATE TABLE account_security (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    failed_logins INTEGER NOT NULL DEFAULT 0 CHECK (failed_logins >= 0),
    locked_until INTEGER NOT NULL DEFAULT 0,
    session_epoch INTEGER NOT NULL DEFAULT 0,
    inactive INTEGER NOT NULL DEFAULT 0 CHECK (inactive IN (0,1)),
    email_verified_at INTEGER,
    demo_verified_at INTEGER,
    restriction_until INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE verification_codes (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    digest TEXT NOT NULL,
    issued_at INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 5),
    purpose TEXT NOT NULL CHECK (purpose IN ('email','recovery')),
    provider TEXT NOT NULL CHECK (provider IN ('demo','smtp'))
);
CREATE TABLE verification_issuance (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    issued_at INTEGER NOT NULL
);
CREATE INDEX verification_recent ON verification_issuance(user_id, issued_at);
CREATE TABLE policy_acceptances (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    version TEXT NOT NULL,
    accepted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, version)
);

