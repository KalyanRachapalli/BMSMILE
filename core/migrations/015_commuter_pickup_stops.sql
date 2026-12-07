ALTER TABLE campus_stops
    ADD COLUMN community_added INTEGER NOT NULL DEFAULT 0 CHECK (community_added IN (0, 1));
ALTER TABLE campus_stops
    ADD COLUMN created_by INTEGER REFERENCES users(id) ON DELETE SET NULL;
CREATE INDEX campus_stops_creator ON campus_stops(created_by) WHERE created_by IS NOT NULL;
