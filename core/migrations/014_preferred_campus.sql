ALTER TABLE commuter_preferences
    ADD COLUMN preferred_campus_id INTEGER REFERENCES campus_stops(id) ON DELETE SET NULL;
ALTER TABLE commuter_preferences
    ADD COLUMN preferred_detour_km REAL CHECK (preferred_detour_km BETWEEN 0 AND 30);
