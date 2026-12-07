CREATE TABLE campus_calendar (
    day TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('holiday','exam','event','special','placement'))
);
CREATE TABLE commute_templates (
    id INTEGER PRIMARY KEY,
    driver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    vehicle_id INTEGER NOT NULL REFERENCES vehicles(id) ON DELETE CASCADE,
    stop_id INTEGER NOT NULL REFERENCES campus_stops(id),
    campus_id INTEGER NOT NULL REFERENCES campus_stops(id),
    direction TEXT NOT NULL CHECK (direction IN ('inbound','outbound')),
    start_min INTEGER NOT NULL CHECK (start_min BETWEEN 0 AND 1439),
    end_min INTEGER NOT NULL CHECK (end_min BETWEEN 1 AND 1440 AND end_min > start_min),
    deadline INTEGER CHECK (deadline BETWEEN 0 AND 1440),
    seats INTEGER NOT NULL CHECK (seats BETWEEN 1 AND 8),
    helmets INTEGER NOT NULL CHECK (helmets IN (0,1)),
    detour_km REAL NOT NULL CHECK (detour_km >= 0),
    weekdays INTEGER NOT NULL CHECK (weekdays BETWEEN 1 AND 127),
    starts_on TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1))
);
CREATE TABLE trips (
    id INTEGER PRIMARY KEY,
    template_id INTEGER REFERENCES commute_templates(id) ON DELETE SET NULL,
    driver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    vehicle_id INTEGER NOT NULL REFERENCES vehicles(id) ON DELETE CASCADE,
    stop_id INTEGER NOT NULL REFERENCES campus_stops(id),
    campus_id INTEGER NOT NULL REFERENCES campus_stops(id),
    direction TEXT NOT NULL CHECK (direction IN ('inbound','outbound')),
    day TEXT NOT NULL,
    start_min INTEGER NOT NULL CHECK (start_min BETWEEN 0 AND 1439),
    end_min INTEGER NOT NULL CHECK (end_min BETWEEN 1 AND 1440 AND end_min > start_min),
    deadline INTEGER CHECK (deadline BETWEEN 0 AND 1440),
    seats INTEGER NOT NULL CHECK (seats BETWEEN 1 AND 8),
    helmets INTEGER NOT NULL CHECK (helmets IN (0,1)),
    detour_km REAL NOT NULL CHECK (detour_km >= 0),
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','cancelled')),
    reconfirm INTEGER NOT NULL DEFAULT 0 CHECK (reconfirm IN (0,1)),
    UNIQUE(template_id, day)
);
CREATE INDEX trip_discovery ON trips(day, direction, campus_id, status, start_min);
CREATE INDEX driver_schedule ON trips(driver_id, day, status);
CREATE TABLE schedule_skips (
    template_id INTEGER NOT NULL REFERENCES commute_templates(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    PRIMARY KEY (template_id, day)
);

