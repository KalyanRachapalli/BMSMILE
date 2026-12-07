CREATE TABLE ride_stops (
    ride_id INTEGER NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
    stop_id INTEGER NOT NULL REFERENCES campus_stops(id),
    sequence INTEGER NOT NULL CHECK (sequence BETWEEN 1 AND 4),
    estimated_offset_minutes INTEGER CHECK (estimated_offset_minutes >= 0),
    PRIMARY KEY (ride_id, sequence),
    UNIQUE (ride_id, stop_id)
);
CREATE TABLE template_stops (
    template_id INTEGER NOT NULL REFERENCES commute_templates(id) ON DELETE CASCADE,
    stop_id INTEGER NOT NULL REFERENCES campus_stops(id),
    sequence INTEGER NOT NULL CHECK (sequence BETWEEN 1 AND 4),
    PRIMARY KEY (template_id, sequence),
    UNIQUE (template_id, stop_id)
);
INSERT INTO ride_stops (ride_id, stop_id, sequence)
    SELECT id, stop_id, 1 FROM trips;
INSERT INTO template_stops (template_id, stop_id, sequence)
    SELECT id, stop_id, 1 FROM commute_templates;
ALTER TABLE bookings ADD COLUMN pickup_stop_id INTEGER REFERENCES campus_stops(id);
UPDATE bookings SET pickup_stop_id=(SELECT stop_id FROM trips WHERE trips.id=bookings.trip_id);
