ALTER TABLE bookings ADD COLUMN confirm_by INTEGER;
UPDATE bookings SET confirm_by=unixepoch('now')+900 WHERE state='accepted';
CREATE INDEX booking_confirmation_deadline ON bookings(confirm_by) WHERE state='accepted';
