ALTER TABLE contact_details ADD COLUMN phone TEXT
    CHECK (phone IS NULL OR length(phone) BETWEEN 8 AND 16);
CREATE TABLE booking_phone_consents (
    booking_id INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    consented_at INTEGER NOT NULL,
    PRIMARY KEY (booking_id,user_id)
);
