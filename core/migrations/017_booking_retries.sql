-- rebuild-with-foreign-key-check
CREATE TABLE bookings_new (
    id INTEGER PRIMARY KEY,
    trip_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    rider_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    start_min INTEGER NOT NULL CHECK (start_min BETWEEN 0 AND 1439),
    end_min INTEGER NOT NULL CHECK (end_min BETWEEN 1 AND 1440 AND end_min > start_min),
    state TEXT NOT NULL CHECK (state IN ('requested','accepted','confirmed','boarded','completed',
        'declined','cancelled','no_show','expired','expired_unresolved','completed_unverified')),
    driver_consent_at TEXT,
    rider_consent_at TEXT,
    fare_paise INTEGER CHECK (fare_paise >= 0),
    requested_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reason TEXT,
    rider_helmet INTEGER NOT NULL DEFAULT 0 CHECK (rider_helmet IN (0,1)),
    vehicle_preference TEXT CHECK (vehicle_preference IN ('car','bike')),
    pickup_stop_id INTEGER NOT NULL REFERENCES campus_stops(id),
    request_token TEXT,
    CHECK ((driver_consent_at IS NULL) = (rider_consent_at IS NULL)
        OR state IN ('accepted','confirmed','boarded','completed'))
);
INSERT INTO bookings_new
    SELECT id,trip_id,rider_id,start_min,end_min,state,driver_consent_at,rider_consent_at,
           fare_paise,requested_at,reason,rider_helmet,vehicle_preference,pickup_stop_id,NULL FROM bookings;
DROP TABLE bookings;
ALTER TABLE bookings_new RENAME TO bookings;
CREATE INDEX booking_rider ON bookings(rider_id, state, trip_id);
CREATE INDEX booking_capacity ON bookings(trip_id, state);
CREATE UNIQUE INDEX booking_active_pair ON bookings(trip_id,rider_id)
    WHERE state IN ('requested','accepted','confirmed','boarded');
CREATE UNIQUE INDEX booking_request_token ON bookings(rider_id,request_token) WHERE request_token IS NOT NULL;
CREATE INDEX booking_history_pair ON bookings(trip_id,rider_id,id);
