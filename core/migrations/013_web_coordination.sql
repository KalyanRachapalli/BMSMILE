CREATE TABLE web_saved_searches (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL CHECK (length(title) BETWEEN 1 AND 40),
    criteria TEXT NOT NULL,
    UNIQUE (user_id,title)
);
CREATE TABLE web_trip_messages (
    id INTEGER PRIMARY KEY,
    booking_id INTEGER NOT NULL REFERENCES bookings(id) ON DELETE CASCADE,
    author_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    phrase TEXT NOT NULL CHECK (phrase IN ('at_pickup','running_late','on_the_way')),
    sent_at INTEGER NOT NULL
);
CREATE INDEX web_trip_messages_booking ON web_trip_messages(booking_id,id);

