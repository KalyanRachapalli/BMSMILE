ALTER TABLE bookings ADD COLUMN boarded_at INTEGER;
CREATE INDEX booking_unresolved ON bookings(state,boarded_at,trip_id)
    WHERE state IN ('confirmed','boarded');
