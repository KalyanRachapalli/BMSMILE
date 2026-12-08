"""Campus-local schedules and dated trip lifecycle."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

import config
from core.campus import iso_day, text_field
from core.clock import campus_now as _campus_now
from core.db import database
from core.mail import enqueue
from core.security import eligible, require_admin, require_eligible

LIVE = ("requested", "accepted", "confirmed")
HELD = ("accepted", "confirmed", "boarded", "completed", "completed_unverified")
BUSY = ("accepted", "confirmed", "boarded")
TRIP_FIELDS = ("vehicle_id","stop_id","campus_id","direction","start_min","end_min","deadline","seats","helmets","detour_km")
TRIP_SELECT = """
    SELECT t.*,s.name AS stop_name,s.zone_id,c.name AS campus_name,p.alias,v.kind,v.model,
           v.passenger_capacity,v.active AS vehicle_active,v.vehicle_review_until,v.licence_review_until,
           s.active AS stop_active,c.active AS campus_active,p.zone_id AS driver_zone
    FROM trips t JOIN campus_stops s ON s.id=t.stop_id JOIN campus_stops c ON c.id=t.campus_id
    JOIN vehicles v ON v.id=t.vehicle_id JOIN profiles p ON p.user_id=t.driver_id
"""


@dataclass(frozen=True)
class Leg:
    vehicle_id: int
    stop_id: int
    campus_id: int
    direction: str
    start_min: int
    end_min: int
    deadline: int | None
    seats: int
    helmets: bool = False
    detour_km: float = 0
    stop_ids: tuple[int, ...] = ()

    @property
    def route(self):
        return self.stop_ids or (self.stop_id,)


def _leg_values(leg):
    return tuple(getattr(leg, field) for field in TRIP_FIELDS)


def validate_pickups(conn, driver_id, leg):
    """Use travel order for both directions, with the driver's zone at their home end."""
    ids = leg.route
    if not 1 <= len(ids) <= 4 or len(set(ids)) != len(ids) or ids[0] != leg.stop_id:
        raise ValueError("Choose one to four different pickup stops in travel order.")
    profile = conn.execute("SELECT zone_id FROM profiles WHERE user_id=?", (driver_id,)).fetchone()
    marks = ",".join("?" for _ in ids)
    zones = {row["id"]:row["zone_id"] for row in conn.execute(
        f"SELECT id,zone_id FROM campus_stops WHERE active=1 AND zone_id IS NOT NULL AND id IN ({marks})", ids,
    )}
    if not profile or len(zones) != len(ids):
        raise ValueError("Choose active residential stops.")
    ordered = [zones[identifier] for identifier in ids]
    home = ordered[0 if leg.direction == "inbound" else -1]
    if home != profile["zone_id"]:
        raise ValueError("Start in your residential zone to go to campus, or end there when leaving campus.")
    if len(set(ordered)) > 1:
        paths = {}
        for row in conn.execute("SELECT corridor_id,zone_id,stop_order FROM corridor_stops"):
            paths.setdefault(row["corridor_id"], {})[row["zone_id"]] = row["stop_order"]
        for path in paths.values():
            if all(zone in path for zone in ordered):
                positions = [path[zone] for zone in ordered]
                if positions == sorted(positions, reverse=leg.direction == "outbound"):
                    break
        else:
            raise ValueError("Order pickup stops along one campus corridor in the direction of travel.")


def pickup_ids(conn, ride_id):
    return tuple(row[0] for row in conn.execute(
        "SELECT stop_id FROM ride_stops WHERE ride_id=? ORDER BY sequence", (ride_id,)
    ))


def _save_ride_stops(conn, ride_id, stop_ids):
    conn.execute("DELETE FROM ride_stops WHERE ride_id=?", (ride_id,))
    conn.executemany("INSERT INTO ride_stops(ride_id,stop_id,sequence) VALUES (?,?,?)",
                     ((ride_id, stop, sequence) for sequence, stop in enumerate(stop_ids, 1)))


def _save_template_stops(conn, template_id, stop_ids):
    conn.execute("DELETE FROM template_stops WHERE template_id=?", (template_id,))
    conn.executemany("INSERT INTO template_stops(template_id,stop_id,sequence) VALUES (?,?,?)",
                     ((template_id, stop, sequence) for sequence, stop in enumerate(stop_ids, 1)))


def campus_now():
    return _campus_now()


def today():
    return campus_now().date()


def interval(start, end, *, minimum=15):
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= 1440 or end - start < minimum:
        raise ValueError(f"Choose a same-day window of at least {minimum} minutes.")


def trip_record(conn, trip_id):
    return conn.execute(TRIP_SELECT + " WHERE t.id=?", (trip_id,)).fetchone()


def is_future(day, end_min):
    now = campus_now()
    return day > now.date().isoformat() or (day == now.date().isoformat() and end_min > now.hour * 60 + now.minute)


def notify(conn, user_id, key, message):
    result = conn.execute("INSERT OR IGNORE INTO notifications (user_id,event_key,message) VALUES (?,?,?)",
                          (user_id,key,message))
    if result.rowcount:
        enqueue(conn, user_id, result.lastrowid, key)


def _leg_check(conn, driver_id, leg, day):
    require_eligible(conn, driver_id)
    interval(leg.start_min, leg.end_min)
    if leg.direction not in {"inbound","outbound"}:
        raise ValueError("Choose an inbound or outbound trip.")
    if leg.deadline is not None:
        if type(leg.deadline) is not int or leg.direction != "inbound" or not leg.end_min <= leg.deadline <= 1440:
            raise ValueError("An inbound deadline must be at or after the campus arrival window.")
    prefs = conn.execute("SELECT role,weekdays FROM commuter_preferences WHERE user_id=?", (driver_id,)).fetchone()
    if prefs and (prefs["role"] == "rider" or not prefs["weekdays"] & (1 << date.fromisoformat(day).weekday())):
        raise PermissionError("Your saved role or weekday availability excludes this offer.")
    if not 0 <= leg.detour_km <= 30:
        raise ValueError("Enter a detour limit between zero and 30 km.")
    vehicle = conn.execute("SELECT * FROM vehicles WHERE id=? AND owner_id=? AND active=1",
                           (leg.vehicle_id,driver_id)).fetchone()
    if not vehicle:
        raise PermissionError("Choose one of your active vehicles.")
    if min(vehicle["vehicle_review_until"] or "", vehicle["licence_review_until"] or "") < day:
        raise PermissionError("Both vehicle and licence reviews must cover the trip date.")
    if type(leg.seats) is not int or not 1 <= leg.seats <= vehicle["passenger_capacity"]:
        raise ValueError("Offered seats must fit the vehicle’s passenger capacity.")
    if vehicle["kind"] == "bike" and leg.helmets is not True:
        raise ValueError("Confirm helmets for both people before offering a two-wheeler journey.")
    validate_pickups(conn, driver_id, leg)
    if not conn.execute("SELECT 1 FROM campus_stops WHERE id=? AND active=1 AND zone_id IS NULL",
                        (leg.campus_id,)).fetchone():
        raise ValueError("Choose an approved campus point.")


def clashes(conn, user_id, day, start, end, *, omit_trip=0, include_offers=True):
    trip_day = date.fromisoformat(day)
    low = (trip_day - timedelta(days=1)).isoformat()
    high = (trip_day + timedelta(days=1)).isoformat()
    rows = conn.execute("""
        SELECT t.day,t.start_min,t.end_min FROM trips t
        WHERE t.day BETWEEN :low AND :high AND t.id<>:omit AND t.status='open' AND
        ((:offers AND t.driver_id=:actor) OR EXISTS (
            SELECT 1 FROM bookings b WHERE b.trip_id=t.id AND b.rider_id=:actor
            AND b.state IN ('accepted','confirmed','boarded')))
    """, {"low":low,"high":high,"omit":omit_trip,"offers":include_offers,"actor":user_id})
    for row in rows:
        offset = (date.fromisoformat(row["day"]) - trip_day).days * 1440
        if start < offset + row["end_min"] + config.TRIP_BUFFER_MINUTES and end + config.TRIP_BUFFER_MINUTES > offset + row["start_min"]:
            return True
    return False


def _insert_trip(conn, driver_id, leg, day, template_id=None):
    if not is_future(day, leg.end_min):
        raise ValueError("Choose a window that has not ended.")
    _leg_check(conn, driver_id, leg, day)
    if clashes(conn, driver_id, day, leg.start_min, leg.end_min):
        raise ValueError("This ride overlaps another journey or its scheduling buffer.")
    calendar = conn.execute("SELECT kind FROM campus_calendar WHERE day=?", (day,)).fetchone()
    names = ",".join(TRIP_FIELDS)
    placeholders = ",".join("?" for _ in TRIP_FIELDS)
    ride_id = conn.execute(f"""INSERT INTO trips (driver_id,day,template_id,reconfirm,{names})
                            VALUES (?,?,?,?,{placeholders})""",
                        (driver_id,day,template_id,int(calendar is not None),*_leg_values(leg))).lastrowid
    _save_ride_stops(conn, ride_id, leg.route)
    return ride_id


def offer(user_id, leg, day, *, weekdays=0, db_path=config.DB_PATH):
    day = iso_day(day)
    if date.fromisoformat(day) < today() or date.fromisoformat(day) > today() + timedelta(days=365):
        raise ValueError("Choose a date between today and one year ahead.")
    if type(weekdays) is not int or not 0 <= weekdays <= 127:
        raise ValueError("Choose valid recurring weekdays.")
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        if not weekdays:
            return _insert_trip(conn,user_id,leg,day)
        first = next((date.fromisoformat(day) + timedelta(days=n) for n in range(7)
                      if weekdays & (1 << (date.fromisoformat(day).weekday()+n)%7)))
        _leg_check(conn,user_id,leg,first.isoformat())
        pref = conn.execute("SELECT weekdays FROM commuter_preferences WHERE user_id=?", (user_id,)).fetchone()
        if pref and weekdays & ~pref[0]:
            raise ValueError("Template weekdays must be within your saved availability.")
        columns = ",".join(TRIP_FIELDS)
        placeholders = ",".join("?" for _ in TRIP_FIELDS)
        identifier = conn.execute(f"""INSERT INTO commute_templates(driver_id,weekdays,starts_on,{columns})
                                     VALUES (?,?,?,{placeholders})""",
                                  (user_id,weekdays,day,*_leg_values(leg))).lastrowid
        conn.executemany("INSERT INTO template_stops VALUES (?,?,?)",
                         ((identifier, stop, sequence) for sequence, stop in enumerate(leg.route, 1)))
        _materialize(conn, today(), driver_id=user_id)
        return identifier


def _materialize(conn, first_day, driver_id=None):
    templates = conn.execute("""SELECT * FROM commute_templates WHERE active=1
                                AND (? IS NULL OR driver_id=?) ORDER BY id""", (driver_id,driver_id)).fetchall()
    created = 0
    for template in templates:
        if not eligible(conn, template["driver_id"]):
            continue
        values = {key:template[key] for key in TRIP_FIELDS}
        values["helmets"] = bool(values["helmets"])
        values["stop_ids"] = tuple(row[0] for row in conn.execute(
            "SELECT stop_id FROM template_stops WHERE template_id=? ORDER BY sequence", (template["id"],)
        ))
        leg = Leg(**values)
        for offset in range(config.TRIP_LOOKAHEAD_DAYS):
            actual = first_day + timedelta(days=offset)
            day = actual.isoformat()
            if day < template["starts_on"] or not template["weekdays"] & (1 << actual.weekday()):
                continue
            exists = conn.execute("""SELECT 1 FROM trips WHERE template_id=? AND day=?
                                      UNION ALL SELECT 1 FROM schedule_skips WHERE template_id=? AND day=?""",
                                  (template["id"],day,template["id"],day)).fetchone()
            if exists or conn.execute("SELECT 1 FROM campus_calendar WHERE day=? AND kind='holiday'", (day,)).fetchone():
                continue
            try:
                _insert_trip(conn,template["driver_id"],leg,day,template["id"])
            except (PermissionError, ValueError):
                continue
            created += 1
    return created


def materialize(db_path=config.DB_PATH):
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        return _materialize(conn, today())


def _pending_requests(conn, trip_id):
    return conn.execute("""
        SELECT b.id,b.rider_id,p.alias FROM bookings b JOIN profiles p ON p.user_id=b.rider_id
        WHERE b.trip_id=? AND b.state='requested' ORDER BY b.id
    """, (trip_id,)).fetchall()


def edit_requests(user_id, trip_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        trip = trip_record(conn, trip_id)
        if not trip or trip["driver_id"] != user_id:
            raise PermissionError("Only the driver can edit this trip.")
        return [{"id":row["id"],"alias":row["alias"]} for row in _pending_requests(conn, trip_id)]


def edit_dated(user_id, trip_id, leg, db_path=config.DB_PATH, *, cancel_request_ids=()):
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        trip = trip_record(conn,trip_id)
        if not trip or trip["driver_id"] != user_id:
            raise PermissionError("Only the driver can edit this trip.")
        if trip["status"] != "open" or not is_future(trip["day"],trip["end_min"]):
            raise ValueError("Only upcoming trips can be edited.")
        _leg_check(conn,user_id,leg,trip["day"])
        if not is_future(trip["day"], leg.end_min):
            raise ValueError("The replacement window has already ended.")
        if _leg_values(leg) == tuple(trip[field] for field in TRIP_FIELDS) and leg.route == pickup_ids(conn, trip_id):
            return
        if conn.execute("""SELECT 1 FROM bookings WHERE trip_id=? AND state IN
                          ('accepted','confirmed','boarded','completed','completed_unverified')""",(trip_id,)).fetchone():
            raise ValueError("There are accepted, confirmed, or completed bookings. Keep this trip or cancel it explicitly.")
        if clashes(conn,user_id,trip["day"],leg.start_min,leg.end_min,omit_trip=trip_id):
            raise ValueError("The updated trip would overlap another journey.")
        pending = _pending_requests(conn, trip_id)
        if {row["id"] for row in pending} != set(cancel_request_ids):
            raise ValueError("The pending requests changed. Review the list before saving the edit.")
        for row in pending:
            conn.execute("UPDATE bookings SET state='cancelled',reason='The driver edited the ride.' WHERE id=?",
                         (row["id"],))
            notify(conn,row["rider_id"],f"driver-edit:{row['id']}",
                   "The driver changed the ride and cancelled your pending request. Search again to review the new offer.")
        assignments = ",".join(f"{name}=?" for name in TRIP_FIELDS)
        conn.execute(f"UPDATE trips SET {assignments} WHERE id=?", (*_leg_values(leg),trip_id))
        _save_ride_stops(conn, trip_id, leg.route)


def _cancel_trip(conn, trip, reason):
    if trip["status"] != "open" or conn.execute(
        "SELECT 1 FROM bookings WHERE trip_id=? AND state IN ('boarded','completed','completed_unverified')", (trip["id"],)
    ).fetchone():
        return False
    now = today().isoformat()
    if trip["day"] < now:
        return False
    for row in conn.execute("""SELECT rider_id,id FROM bookings WHERE trip_id=?
                              AND state IN ('requested','accepted','confirmed')""", (trip["id"],)).fetchall():
        notify(conn,row["rider_id"],f"driver-cancel:{row['id']}","A driver cancelled a journey. Check My Trips for details and Find a Ride for alternatives.")
        conn.execute("DELETE FROM booking_phone_consents WHERE booking_id=?",(row["id"],))
    conn.execute("""UPDATE bookings SET state='cancelled',reason=?,driver_consent_at=NULL,rider_consent_at=NULL
                    WHERE trip_id=? AND state IN ('requested','accepted','confirmed')""", (reason,trip["id"]))
    conn.execute("UPDATE trips SET status='cancelled' WHERE id=?", (trip["id"],))
    return True


def cancel_trip(user_id, trip_id, reason="", db_path=config.DB_PATH):
    reason = text_field(reason,"Reason",180) if reason.strip() else None
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        trip = trip_record(conn,trip_id)
        if not trip or trip["driver_id"] != user_id:
            raise PermissionError("Only the driver can cancel this trip.")
        return _cancel_trip(conn,trip,reason)


def close_account_journeys(conn, user_id):
    for trip in conn.execute("SELECT * FROM trips WHERE driver_id=? AND status='open' AND day>=?",
                             (user_id,today().isoformat())).fetchall():
        _cancel_trip(conn,trip,None)
    for row in conn.execute("""SELECT b.id,t.driver_id FROM bookings b JOIN trips t ON t.id=b.trip_id
                               WHERE b.rider_id=? AND t.day>=? AND b.state IN ('requested','accepted','confirmed')""",
                            (user_id,today().isoformat())).fetchall():
        notify(conn,row["driver_id"],f"account-cancel:{row['id']}","A seat booking closed because the rider is no longer eligible.")
        conn.execute("DELETE FROM booking_phone_consents WHERE booking_id=?",(row["id"],))
        conn.execute("UPDATE bookings SET state='cancelled',driver_consent_at=NULL,rider_consent_at=NULL WHERE id=?",(row["id"],))


def skip_day(user_id, template_id, day, db_path=config.DB_PATH):
    day = iso_day(day)
    if day < today().isoformat():
        raise ValueError("Past dates cannot be skipped.")
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        if not conn.execute("SELECT 1 FROM commute_templates WHERE id=? AND driver_id=?", (template_id,user_id)).fetchone():
            raise PermissionError("Only the template owner can skip a date.")
        trip = conn.execute("SELECT * FROM trips WHERE template_id=? AND day=?", (template_id,day)).fetchone()
        if trip and trip["status"] == "open":
            if conn.execute("SELECT 1 FROM bookings WHERE trip_id=? AND state IN ('accepted','confirmed','boarded','completed','completed_unverified')",
                            (trip["id"],)).fetchone():
                raise ValueError("This dated trip has a commitment. Cancel it explicitly from My Trips.")
            _cancel_trip(conn,trip,None)
        conn.execute("INSERT OR IGNORE INTO schedule_skips VALUES (?,?)",(template_id,day))


def stop_template(user_id, template_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        return conn.execute("UPDATE commute_templates SET active=0 WHERE driver_id=? AND id=?",
                            (user_id,template_id)).rowcount == 1


def templates(user_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        return conn.execute("SELECT * FROM commute_templates WHERE driver_id=? ORDER BY id DESC", (user_id,)).fetchall()


def calendar(db_path=config.DB_PATH):
    with database(db_path) as conn:
        return conn.execute("SELECT * FROM campus_calendar WHERE day>=? ORDER BY day LIMIT 100",(today().isoformat(),)).fetchall()


def set_calendar(admin_id, day, label, kind, db_path=config.DB_PATH):
    day = iso_day(day)
    label = text_field(label,"Calendar label",100)
    if kind not in {"holiday","exam","event","special","placement"} or day < today().isoformat():
        raise ValueError("Choose a supported category and a current or future date.")
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        require_admin(conn,admin_id)
        prior = conn.execute("SELECT label,kind FROM campus_calendar WHERE day=?",(day,)).fetchone()
        if prior and tuple(prior) == (label,kind):
            return
        conn.execute("""INSERT INTO campus_calendar VALUES (?,?,?) ON CONFLICT(day) DO UPDATE
                        SET label=excluded.label,kind=excluded.kind""", (day,label,kind))
        for trip in conn.execute("SELECT id,driver_id FROM trips WHERE day=? AND status='open'",(day,)).fetchall():
            conn.execute("UPDATE trips SET reconfirm=1 WHERE id=?", (trip["id"],))
            key = f"calendar:{trip['id']}:{kind}:{label}"
            notify(conn,trip["driver_id"],key,"A campus calendar change needs your trip reconfirmation.")
            for booking in conn.execute("""SELECT rider_id FROM bookings WHERE trip_id=?
                    AND state IN ('requested','accepted','confirmed')""",(trip["id"],)):
                notify(conn,booking["rider_id"],key,"A campus calendar entry changed. Check your dated journey before travelling.")


def reconfirm(user_id, trip_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        require_eligible(conn,user_id)
        return conn.execute("""UPDATE trips SET reconfirm=0 WHERE driver_id=? AND id=?
                               AND status='open' AND day>=? AND reconfirm=1""",
                            (user_id,trip_id,today().isoformat())).rowcount == 1


def record_interest(user_id, direction, start, end, weekdays, db_path=config.DB_PATH):
    interval(start,end)
    if direction not in {"inbound","outbound"} or type(weekdays) is not int or not 1 <= weekdays <= 127:
        raise ValueError("Choose a direction and available weekdays.")
    with database(db_path) as conn:
        require_eligible(conn,user_id)
        zone = conn.execute("SELECT zone_id FROM profiles WHERE user_id=?",(user_id,)).fetchone()[0]
        conn.execute("""INSERT INTO commute_interest VALUES (?,?,?,?,?,?)
                        ON CONFLICT(user_id,direction) DO UPDATE SET zone_id=excluded.zone_id,
                        start_min=excluded.start_min,end_min=excluded.end_min,weekdays=excluded.weekdays""",
                     (user_id,direction,zone,start,end,weekdays))

