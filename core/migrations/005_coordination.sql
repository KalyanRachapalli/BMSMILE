CREATE TABLE notifications (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    event_key TEXT NOT NULL,
    message TEXT NOT NULL,
    read_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, event_key)
);
CREATE INDEX notification_inbox ON notifications(user_id, id DESC);
CREATE TABLE settlements (
    booking_id INTEGER PRIMARY KEY REFERENCES bookings(id) ON DELETE CASCADE,
    method TEXT CHECK (method IN ('cash','upi')),
    state TEXT NOT NULL CHECK (state IN ('payer_marked','receipt_confirmed','disputed')),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

