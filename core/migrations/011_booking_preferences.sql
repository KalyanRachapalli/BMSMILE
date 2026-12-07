ALTER TABLE bookings ADD COLUMN rider_helmet INTEGER NOT NULL DEFAULT 0 CHECK (rider_helmet IN (0,1));
ALTER TABLE bookings ADD COLUMN vehicle_preference TEXT CHECK (vehicle_preference IN ('car','bike'));

