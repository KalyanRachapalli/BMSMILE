CREATE INDEX trip_search_window
    ON trips(day,direction,status,start_min,id,end_min,campus_id);
CREATE INDEX ride_stop_by_stop
    ON ride_stops(stop_id,ride_id);
CREATE INDEX booking_trip_rider_state
    ON bookings(trip_id,rider_id,state);
CREATE INDEX booking_trip_state_rider
    ON bookings(trip_id,state,rider_id);
