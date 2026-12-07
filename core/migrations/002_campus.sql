CREATE TABLE campus_roster (
    identity_id TEXT PRIMARY KEY,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    category TEXT NOT NULL CHECK (category IN ('student','faculty','staff')),
    active INTEGER NOT NULL CHECK (active IN (0,1))
);
CREATE TABLE commuter_preferences (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('driver','rider','both')),
    weekdays INTEGER NOT NULL CHECK (weekdays BETWEEN 1 AND 127),
    vehicle_kind TEXT CHECK (vehicle_kind IN ('car','bike')),
    wait_minutes INTEGER NOT NULL CHECK (wait_minutes BETWEEN 0 AND 60),
    no_smoking INTEGER NOT NULL CHECK (no_smoking IN (0,1)),
    preferred_stop_id INTEGER REFERENCES campus_stops(id)
);
CREATE TABLE campus_stops (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    zone_id TEXT REFERENCES zones(id),
    lat REAL CHECK (lat BETWEEN -90 AND 90),
    lon REAL CHECK (lon BETWEEN -180 AND 180),
    active INTEGER NOT NULL CHECK (active IN (0,1)),
    CHECK ((lat IS NULL) = (lon IS NULL))
);
CREATE UNIQUE INDEX stop_name_zone ON campus_stops(coalesce(zone_id, ''), lower(name));
CREATE TABLE vehicles (
    id INTEGER PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('car','bike')),
    model TEXT NOT NULL,
    colour TEXT NOT NULL,
    registration TEXT NOT NULL,
    passenger_capacity INTEGER NOT NULL CHECK (passenger_capacity BETWEEN 1 AND 8),
    fuel TEXT NOT NULL CHECK (fuel IN ('petrol','diesel')),
    mileage REAL NOT NULL CHECK (mileage > 0),
    vehicle_review_until TEXT,
    licence_review_until TEXT,
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0,1)),
    UNIQUE (owner_id, registration),
    CHECK (kind <> 'bike' OR passenger_capacity = 1)
);
CREATE TABLE blocks (
    blocker_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    blocked_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (blocker_id, blocked_id),
    CHECK (blocker_id <> blocked_id)
);

