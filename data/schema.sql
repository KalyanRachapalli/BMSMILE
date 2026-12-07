-- Campus coordinates are public configuration in zones.json.
-- The zones table contains only residential dropdown options.
CREATE TABLE IF NOT EXISTS zones (
    id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL UNIQUE,
    lat REAL NOT NULL CHECK (lat BETWEEN -90 AND 90),
    lon REAL NOT NULL CHECK (lon BETWEEN -180 AND 180)
);

CREATE TABLE IF NOT EXISTS zone_neighbors (
    zone_id TEXT NOT NULL REFERENCES zones(id) ON DELETE CASCADE,
    neighbor_id TEXT NOT NULL REFERENCES zones(id) ON DELETE CASCADE,
    PRIMARY KEY (zone_id, neighbor_id),
    CHECK (zone_id <> neighbor_id)
);

CREATE TABLE IF NOT EXISTS corridors (
    id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL UNIQUE,
    bmtc_bus_placeholder INTEGER NOT NULL CHECK (bmtc_bus_placeholder IN (0, 1)),
    metro_feeder_placeholder INTEGER NOT NULL CHECK (metro_feeder_placeholder IN (0, 1))
);

CREATE TABLE IF NOT EXISTS corridor_stops (
    corridor_id TEXT NOT NULL REFERENCES corridors(id) ON DELETE CASCADE,
    zone_id TEXT NOT NULL REFERENCES zones(id) ON DELETE CASCADE,
    stop_order INTEGER NOT NULL CHECK (stop_order >= 1),
    PRIMARY KEY (corridor_id, stop_order),
    UNIQUE (corridor_id, zone_id)
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    password_hash BLOB NOT NULL,
    account_role TEXT NOT NULL DEFAULT 'commuter' CHECK (account_role IN ('commuter', 'admin')),
    privacy_consented_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- The college email doubles as the login identifier and contact channel.
CREATE TABLE IF NOT EXISTS contact_details (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    email TEXT NOT NULL COLLATE NOCASE UNIQUE
);

-- Store local clock windows as minutes since midnight. An end of 1440 means 24:00.
CREATE TABLE IF NOT EXISTS profiles (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    alias TEXT NOT NULL CHECK (length(trim(alias)) BETWEEN 1 AND 40),
    campus_role TEXT NOT NULL CHECK (campus_role IN ('student', 'staff')),
    zone_id TEXT NOT NULL REFERENCES zones(id),
    arrival_start INTEGER NOT NULL CHECK (arrival_start BETWEEN 0 AND 1439),
    arrival_end INTEGER NOT NULL CHECK (arrival_end BETWEEN 1 AND 1440 AND arrival_end > arrival_start),
    departure_start INTEGER NOT NULL CHECK (departure_start BETWEEN 0 AND 1439),
    departure_end INTEGER NOT NULL CHECK (departure_end BETWEEN 1 AND 1440 AND departure_end > departure_start),
    current_mode TEXT NOT NULL CHECK (current_mode IN ('car', 'bike', 'bus', 'metro', 'walk', 'cycle')),
    vehicle_type TEXT CHECK (vehicle_type IN ('car', 'bike')),
    fuel_type TEXT CHECK (fuel_type IN ('petrol', 'diesel')),
    mileage_km_per_litre REAL CHECK (mileage_km_per_litre > 0),
    seats_offered INTEGER NOT NULL DEFAULT 0 CHECK (seats_offered >= 0),
    seats_needed INTEGER NOT NULL DEFAULT 0 CHECK (seats_needed >= 0),
    willing_to_switch INTEGER NOT NULL DEFAULT 0 CHECK (willing_to_switch IN (0, 1)),
    CHECK (seats_offered = 0 OR seats_needed = 0)
);

CREATE INDEX IF NOT EXISTS idx_profiles_zone_arrival
    ON profiles(zone_id, arrival_start, arrival_end);
CREATE INDEX IF NOT EXISTS idx_profiles_arrival
    ON profiles(arrival_start, arrival_end);
CREATE INDEX IF NOT EXISTS idx_profiles_departure
    ON profiles(departure_start, departure_end);

CREATE TABLE IF NOT EXISTS match_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    requester_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'rejected')),
    requester_accepted_at TEXT,
    recipient_accepted_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (requester_id <> recipient_id),
    CHECK (
        (status = 'accepted') =
        (requester_accepted_at IS NOT NULL AND recipient_accepted_at IS NOT NULL)
    )
);

-- One relationship per pair, even if the users request each other concurrently.
CREATE UNIQUE INDEX IF NOT EXISTS idx_match_requests_pair
    ON match_requests(min(requester_id, recipient_id), max(requester_id, recipient_id));
CREATE INDEX IF NOT EXISTS idx_match_requests_requester
    ON match_requests(requester_id, status);
CREATE INDEX IF NOT EXISTS idx_match_requests_recipient
    ON match_requests(recipient_id, status);

CREATE TABLE IF NOT EXISTS impact_logs (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    month TEXT NOT NULL CHECK (
        month GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
        AND substr(month, 6, 2) BETWEEN '01' AND '12'
    ),
    adopted_mode TEXT NOT NULL CHECK (adopted_mode IN ('carpool', 'bus', 'metro', 'walk', 'cycle')),
    fuel_saved_litres REAL NOT NULL CHECK (fuel_saved_litres >= 0),
    savings_inr REAL NOT NULL CHECK (savings_inr >= 0),
    co2_saved_kg REAL NOT NULL CHECK (co2_saved_kg >= 0),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, month)
);
