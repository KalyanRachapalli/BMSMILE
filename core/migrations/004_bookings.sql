CREATE TABLE bookings (
    id INTEGER PRIMARY KEY,
    trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    rider_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    start_min INTEGER NOT NULL CHECK (start_min BETWEEN 0 AND 1439),
    end_min INTEGER NOT NULL CHECK (end_min BETWEEN 1 AND 1440 AND end_min > start_min),
    state TEXT NOT NULL CHECK (state IN ('requested','accepted','confirmed','boarded','completed','declined','cancelled','no_show','expired')),
    driver_consent_at TEXT,
    rider_consent_at TEXT,
    fare_paise INTEGER CHECK (fare_paise >= 0),
    requested_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reason TEXT,
    UNIQUE(trip_id, rider_id),
    CHECK ((driver_consent_at IS NULL) = (rider_consent_at IS NULL) OR state IN ('accepted','confirmed','boarded','completed'))
);
CREATE INDEX booking_rider ON bookings(rider_id, state, trip_id);
CREATE INDEX booking_capacity ON bookings(trip_id, state);
CREATE TABLE commute_interest (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    direction TEXT NOT NULL CHECK (direction IN ('inbound','outbound')),
    zone_id TEXT NOT NULL REFERENCES zones(id),
    start_min INTEGER NOT NULL CHECK (start_min BETWEEN 0 AND 1439),
    end_min INTEGER NOT NULL CHECK (end_min BETWEEN 1 AND 1440 AND end_min > start_min),
    weekdays INTEGER NOT NULL CHECK (weekdays BETWEEN 1 AND 127),
    PRIMARY KEY (user_id, direction)
);

