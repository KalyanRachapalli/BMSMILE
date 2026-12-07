ALTER TABLE notification_preferences ADD COLUMN email_notifications INTEGER NOT NULL DEFAULT 1
    CHECK (email_notifications IN (0,1));
CREATE TABLE notification_email_outbox (
    notification_id INTEGER PRIMARY KEY REFERENCES notifications(id) ON DELETE CASCADE,
    attempts INTEGER NOT NULL DEFAULT 0,
    retry_at INTEGER NOT NULL DEFAULT 0,
    lease_until INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','sent','skipped','failed'))
);
CREATE INDEX notification_email_due ON notification_email_outbox(retry_at,lease_until) WHERE status='pending';
