"""Ride discovery and transactional seat allocation."""

from decimal import Decimal, ROUND_DOWN
from datetime import date, datetime, timedelta
from heapq import nsmallest
from itertools import combinations, islice

import config
from core.campus import iso_day, text_field
from core.clock import window_at
from core.db import database
from core.routing import OfflineRouting
from core.security import eligible, require_eligible
from core.trips import HELD, LIVE, TRIP_SELECT, campus_now, clashes, interval, is_future, notify, pickup_ids, today, trip_record

ACTIVE_REQUESTS = (*LIVE, "boarded")
MAX_ATTEMPTS = 4


def _retry_allowed(history):
    if len(history) >= MAX_ATTEMPTS:
        return False
    return all(row["state"] != "declined" for row in history[:-1])


def _request_history(conn, rider, trip_id):
    return conn.execute("SELECT state FROM bookings WHERE trip_id=? AND rider_id=? ORDER BY id",
                        (trip_id, rider)).fetchall()

def blocked(conn, a, b):
    return conn.execute("""SELECT 1 FROM blocks WHERE (blocker_id=? AND blocked_id=?) OR
                          (blocker_id=? AND blocked_id=?)""",(a,b,b,a)).fetchone() is not None


def participants(conn, trip_id):
    return conn.execute("""SELECT b.*,p.alias FROM bookings b JOIN profiles p ON p.user_id=b.rider_id
                            WHERE b.trip_id=? AND b.state IN ('accepted','confirmed','boarded','completed','completed_unverified')
                            ORDER BY b.id""",(trip_id,)).fetchall()


def fare(trip, network):
    # Fix contributions at the offered occupancy. The driver absorbs empty seats.
    route = OfflineRouting().estimate(network,zone_id=trip["driver_zone"])
    total = (Decimal(str(route.distance_km)) * config.ESTIMATED_RUNNING_PAISE_PER_KM[trip["kind"]]).quantize(Decimal("1"), rounding=ROUND_DOWN)
    return int(total) // (trip["seats"] + 1), int(total) // 2, route


def _fit(conn, rider, trip, stop_id, start, end, vehicle_kind, helmets, *, selected=(), own_booking=None, context=None):
    if context is None:
        rider_ok,driver_ok=eligible(conn,rider),eligible(conn,trip["driver_id"])
    else:
        eligible_users=context["eligible"]
        if rider not in eligible_users:
            eligible_users[rider]=eligible(conn,rider)
        if trip["driver_id"] not in eligible_users:
            eligible_users[trip["driver_id"]]=eligible(conn,trip["driver_id"])
        rider_ok,driver_ok=eligible_users[rider],eligible_users[trip["driver_id"]]
    if rider == trip["driver_id"] or not rider_ok or not driver_ok:
        return None
    if trip["status"] != "open" or trip["reconfirm"]:
        return None
    future = (is_future(trip["day"],trip["end_min"]) if context is None else
              trip["day"]>context["now"].date().isoformat() or
              (trip["day"]==context["now"].date().isoformat() and trip["end_min"]>context["now"].hour*60+context["now"].minute))
    if not future:
        return None
    if not (trip["campus_active"] and trip["vehicle_active"]
            and trip["seats"] <= trip["passenger_capacity"]
            and min(trip["licence_review_until"] or "",trip["vehicle_review_until"] or "") >= trip["day"]):
        return None
    stop = (context["stops"].get(trip["id"]) if context is not None else None)
    if context is None:
        stop = conn.execute("""
            SELECT s.zone_id,s.name,rs.sequence FROM ride_stops rs JOIN campus_stops s ON s.id=rs.stop_id
            WHERE rs.ride_id=? AND rs.stop_id=? AND s.active=1
        """, (trip["id"], stop_id)).fetchone()
    if not stop or (vehicle_kind and vehicle_kind != trip["kind"]) or (trip["kind"] == "bike" and not helmets):
        return None
    profile = context["profile"] if context is not None else conn.execute(
        "SELECT zone_id FROM profiles WHERE user_id=?", (rider,)).fetchone()
    if profile["zone_id"] != stop["zone_id"]:
        return None
    prefs = context["preferences"] if context is not None else conn.execute(
        "SELECT role,weekdays,vehicle_kind,no_smoking FROM commuter_preferences WHERE user_id=?", (rider,)).fetchone()
    if prefs:
        weekday=(date.fromisoformat(trip["day"]).weekday() if context is None else context["weekday"])
        if (prefs["role"] == "driver" or not prefs["weekdays"] & (1 << weekday)
            or (prefs["vehicle_kind"] and prefs["vehicle_kind"] != trip["kind"])):
            return None
    if context is None:
        if clashes(conn,rider,trip["day"],trip["start_min"],trip["end_min"],omit_trip=trip["id"]):
            return None
        existing = participants(conn,trip["id"])
    else:
        current_day=date.fromisoformat(trip["day"])
        if any(row["id"]!=trip["id"] and start < (date.fromisoformat(row["day"])-current_day).days*1440+row["end_min"]+config.TRIP_BUFFER_MINUTES
               and end+config.TRIP_BUFFER_MINUTES > (date.fromisoformat(row["day"])-current_day).days*1440+row["start_min"]
               for row in context["clashes"]):
            return None
        existing = context["participants"].get(trip["id"],())
    group = [row for row in existing if row["id"] != own_booking] + list(selected)
    if context is None:
        blocked_check=lambda a,b:blocked(conn,a,b)
    else:
        blocked_check=context["is_blocked"]
    if len(group) >= trip["seats"] or blocked_check(rider,trip["driver_id"]):
        return None
    if any(blocked_check(rider,other["rider_id"]) for other in group):
        return None
    if any(blocked_check(left["rider_id"],right["rider_id"]) for left,right in combinations(group,2)):
        return None
    common_start = max([trip["start_min"],start] + [r["start_min"] for r in group])
    common_end = min([trip["end_min"],end] + [r["end_min"] for r in group])
    overlap = common_end-common_start
    if overlap < config.MIN_ARRIVAL_OVERLAP:
        return None
    shorter = min(trip["end_min"]-trip["start_min"],end-start)
    # First-stop matches retain their score. Later stops lose two points per position.
    score = round(70 + 30 * overlap / shorter - 2 * (stop["sequence"] - 1), 1)
    return score, overlap, stop


def discover(rider, day, direction, stop_id, start, end, vehicle_kind, helmets, network,
             *, page=0, db_path=config.DB_PATH, campus_id=None, minimum_seats=1,
             maximum_paise=None, sort="match", trip_id=None):
    day = iso_day(day)
    interval(start,end)
    if direction not in {"inbound","outbound"} or vehicle_kind not in {None,"car","bike"}:
        raise ValueError("Choose a supported direction and vehicle type.")
    with database(db_path) as conn:
        conn.execute("BEGIN")
        require_eligible(conn,rider)
        search_select=TRIP_SELECT.replace("SELECT t.*", "SELECT t.*,candidate.sequence AS pickup_sequence,pick.zone_id AS pickup_zone,pick.name AS pickup_name")
        rows = list(conn.execute(search_select + """
            JOIN ride_stops candidate ON candidate.ride_id=t.id AND candidate.stop_id=?
            JOIN campus_stops pick ON pick.id=candidate.stop_id AND pick.active=1
            WHERE t.day=? AND t.direction=? AND t.status='open'
              AND (? IS NULL OR t.campus_id=?) AND (? IS NULL OR t.id=?)
              AND t.start_min<=? AND t.end_min>=? AND NOT EXISTS
              (SELECT 1 FROM bookings b WHERE b.trip_id=t.id AND b.rider_id=?
               AND b.state IN ('requested','accepted','confirmed','boarded'))
            ORDER BY t.start_min,t.id""", (stop_id,day,direction,campus_id,campus_id,trip_id,trip_id,end-config.MIN_ARRIVAL_OVERLAP,
                                           start+config.MIN_ARRIVAL_OVERLAP,rider)))
        trip_ids=[row["id"] for row in rows]
        history_by_trip={}
        participant_by_trip={}
        if trip_ids:
            marks=",".join("?" for _ in trip_ids)
            for record in conn.execute(f"SELECT trip_id,state FROM bookings WHERE rider_id=? AND trip_id IN ({marks}) ORDER BY trip_id,id",
                                       (rider,*trip_ids)):
                history_by_trip.setdefault(record["trip_id"],[]).append(record)
            for record in conn.execute(f"""SELECT b.*,p.alias FROM bookings b JOIN profiles p ON p.user_id=b.rider_id
                                          WHERE b.trip_id IN ({marks}) AND b.state IN
                                          ('accepted','confirmed','boarded','completed','completed_unverified')
                                          ORDER BY b.id""",trip_ids):
                participant_by_trip.setdefault(record["trip_id"],[]).append(record)
        low=(date.fromisoformat(day)-timedelta(days=1)).isoformat()
        high=(date.fromisoformat(day)+timedelta(days=1)).isoformat()
        clash_rows=list(conn.execute("""SELECT t.id,t.day,t.start_min,t.end_min FROM trips t
             WHERE t.day BETWEEN ? AND ? AND t.status='open' AND
             (t.driver_id=? OR EXISTS(SELECT 1 FROM bookings b WHERE b.trip_id=t.id AND b.rider_id=?
                                      AND b.state IN ('accepted','confirmed','boarded')))""",
                                    (low,high,rider,rider)))
        related_users={rider,*[row["driver_id"] for row in rows],
                       *[booking["rider_id"] for group in participant_by_trip.values() for booking in group]}
        related=tuple(related_users)
        marks=",".join("?" for _ in related)
        block_pairs={(row["blocker_id"],row["blocked_id"]) for row in conn.execute(
            f"SELECT blocker_id,blocked_id FROM blocks WHERE blocker_id IN ({marks}) OR blocked_id IN ({marks})",
            (*related,*related))}
        context={"eligible":{rider:True},"profile":conn.execute("SELECT zone_id FROM profiles WHERE user_id=?",(rider,)).fetchone(),
                 "preferences":conn.execute("SELECT role,weekdays,vehicle_kind,no_smoking FROM commuter_preferences WHERE user_id=?",(rider,)).fetchone(),
                 "participants":participant_by_trip,"clashes":clash_rows,
                 "stops":{row["id"]:{"zone_id":row["pickup_zone"],"name":row["pickup_name"],"sequence":row["pickup_sequence"]} for row in rows},
                 "is_blocked":lambda a,b:(a,b) in block_pairs or (b,a) in block_pairs,
                 "now":campus_now(),"weekday":date.fromisoformat(day).weekday()}
        matches = []
        fare_cache={}
        for trip in rows:
            if not _retry_allowed(history_by_trip.get(trip["id"],[])):
                continue
            fit = _fit(conn,rider,trip,stop_id,start,end,vehicle_kind,helmets,context=context)
            if fit:
                fare_key=(trip["driver_zone"],trip["kind"],trip["seats"])
                if fare_key not in fare_cache:
                    fare_cache[fare_key]=fare(trip,network)
                cost, high, route = fare_cache[fare_key]
                available = trip["seats"]-len(participants(conn,trip["id"]))
                if available < minimum_seats or (maximum_paise is not None and cost > maximum_paise):
                    continue
                matches.append({
                    "id":trip["id"],"alias":trip["alias"],"kind":trip["kind"],"zone":fit[2]["zone_id"],
                    "start":trip["start_min"],"end":trip["end_min"],"campus":trip["campus_name"],
                    "available":available,"score":fit[0],"overlap":fit[1],
                    "fare":cost,"high":high,"distance":route.distance_km,
                    "pickup":fit[2]["name"],"day":trip["day"],"direction":trip["direction"],
                    "stop_id":stop_id,"campus_id":trip["campus_id"],
                })
    order = {
        "match": lambda m: (-m["score"],-m["overlap"],m["start"],m["id"]),
        "earliest": lambda m: (m["start"],-m["score"],m["id"]),
        "cost": lambda m: (m["fare"],-m["score"],m["id"]),
        "distance": lambda m: (m["distance"],-m["score"],m["id"]),
    }
    needed=(max(0,page)+1)*10
    return nsmallest(needed,matches,key=order[sort])[max(0,page)*10:needed]


def request_seat(rider, trip_id, stop_id, start, end, vehicle_kind, helmets, db_path=config.DB_PATH, *,
                 request_token=None):
    interval(start,end)
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        if request_token:
            previous = conn.execute("""
                SELECT trip_id,pickup_stop_id,start_min,end_min,vehicle_preference,rider_helmet
                FROM bookings WHERE rider_id=? AND request_token=?
            """, (rider, request_token)).fetchone()
            if previous:
                return tuple(previous) == (trip_id, stop_id, start, end, vehicle_kind, int(bool(helmets)))
        history = _request_history(conn, rider, trip_id)
        if any(row["state"] in ACTIVE_REQUESTS for row in history):
            return False
        if not _retry_allowed(history):
            raise ValueError("You have reached the request limit for this ride.")
        trip = trip_record(conn,trip_id)
        if not trip or not _fit(conn,rider,trip,stop_id,start,end,vehicle_kind,helmets):
            raise ValueError("This journey no longer fits your time, availability or eligibility.")
        row = conn.execute("""INSERT INTO bookings(trip_id,rider_id,start_min,end_min,state,rider_helmet,
                                                    vehicle_preference,pickup_stop_id,request_token)
                              VALUES (?,?,?,?,'requested',?,?,?,?)""",
                           (trip_id,rider,start,end,int(bool(helmets)),vehicle_kind,stop_id,request_token))
        if row.rowcount != 1:
            return False
        notify(conn,trip["driver_id"],f"request:{row.lastrowid}","A commuter requested a seat. Review My Trips.")
        return True


def _booking(conn, booking_id):
    row = conn.execute("SELECT * FROM bookings WHERE id=?",(booking_id,)).fetchone()
    trip = trip_record(conn,row["trip_id"]) if row else None
    if not row or not trip:
        raise ValueError("This booking is unavailable.")
    return row,trip


def _booking_fit(conn, row, trip, *, selected=(), own_booking=None):
    return _fit(conn,row["rider_id"],trip,row["pickup_stop_id"] or trip["stop_id"],row["start_min"],row["end_min"],
                row["vehicle_preference"],bool(row["rider_helmet"]),selected=selected,own_booking=own_booking)


def _check_pair(conn, viewer, booking_id):
    row, trip = _booking(conn,booking_id)
    if viewer not in (row["rider_id"],trip["driver_id"]):
        raise PermissionError("Only a booking participant can take this action.")
    return row, trip


def confirmation_deadline(trip):
    now = campus_now()
    start = datetime.fromisoformat(trip["day"]).replace(tzinfo=now.tzinfo) + timedelta(minutes=trip["start_min"])
    desired = min(now + timedelta(hours=config.CONFIRM_HOURS),
                  start - timedelta(minutes=config.CONFIRM_LEAD_MINUTES))
    return int(max(desired, now + timedelta(minutes=15)).timestamp())


def _close_unresolved(conn, now):
    cutoff = int((now - timedelta(hours=6)).timestamp())
    candidates = conn.execute("""
        SELECT b.id,b.state,b.boarded_at,b.rider_id,t.driver_id,t.day,t.end_min
        FROM bookings b JOIN trips t ON t.id=b.trip_id
        WHERE (b.state='confirmed' AND t.day<=?) OR
              (b.state='boarded' AND (b.boarded_at IS NULL OR b.boarded_at<=?))
    """, (now.date().isoformat(),cutoff)).fetchall()
    for row in candidates:
        end = datetime.fromisoformat(row["day"]).replace(tzinfo=now.tzinfo)+timedelta(minutes=row["end_min"])
        if row["state"] == "confirmed" and now >= end+timedelta(minutes=config.TRIP_BUFFER_MINUTES):
            state = "expired_unresolved"
            message = "A booking expired without boarding. You can still report a concern from My Trips."
        elif row["state"] == "boarded" and (row["boarded_at"] or int(end.timestamp())) <= cutoff:
            state = "completed_unverified"
            message = "The arrival confirmation window ended without confirmation from both participants."
        else:
            continue
        conn.execute("UPDATE bookings SET state=?,driver_consent_at=NULL,rider_consent_at=NULL WHERE id=?",
                     (state,row["id"]))
        conn.execute("DELETE FROM booking_phone_consents WHERE booking_id=?",(row["id"],))
        conn.execute("DELETE FROM boarding_codes WHERE booking_id=?", (row["id"],))
        for recipient in (row["driver_id"],row["rider_id"]):
            notify(conn,recipient,f"{state}:{row['id']}",message)


def act(user_id, booking_id, action, *, network=None, agree=False, reason="", db_path=config.DB_PATH):
    reason = text_field(reason,"Reason",180) if reason.strip() else None
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row,trip = _check_pair(conn,user_id,booking_id)
        rider, driver = row["rider_id"], trip["driver_id"]
        current = row["state"]
        if action in {"accept","decline"} and user_id == driver and current == "requested":
            if action == "accept":
                if not network or not _booking_fit(conn,row,trip):
                    raise ValueError("This request no longer fits the trip or group. Review capacity and availability.")
                cost = fare(trip,network)[0]
                conn.execute("UPDATE bookings SET state='accepted',fare_paise=?,confirm_by=? WHERE id=?",
                             (cost,confirmation_deadline(trip),booking_id))
            else:
                conn.execute("UPDATE bookings SET state='declined' WHERE id=?",(booking_id,))
            outcome = "declined" if action == "decline" else "accepted"
            notify(conn,rider,f"{action}:{booking_id}",f"Your seat request was {outcome}. Review My Trips.")
        elif action == "confirm" and user_id == rider and current == "accepted" and agree:
            if row["confirm_by"] is not None and int(campus_now().timestamp()) >= row["confirm_by"]:
                raise ValueError("The confirmation deadline has passed. Search for the ride again.")
            if not _booking_fit(conn,row,trip,own_booking=booking_id):
                raise ValueError("This booking is no longer eligible to confirm.")
            conn.execute("UPDATE bookings SET state='confirmed' WHERE id=?",(booking_id,))
            notify(conn,driver,f"confirm:{booking_id}","A rider confirmed a seat and its estimated contribution.")
        elif action == "cancel" and current in LIVE:
            conn.execute("""UPDATE bookings SET state='cancelled',driver_consent_at=NULL,rider_consent_at=NULL,reason=?
                            WHERE id=?""", (reason,booking_id))
            if user_id == driver:
                notify(conn,rider,f"driver-seat-cancel:{booking_id}","The driver cancelled your seat booking. Review My Trips for details.")
            else:
                notify(conn,driver,f"cancel:{booking_id}","A seat booking was cancelled by the rider.")
            conn.execute("DELETE FROM booking_phone_consents WHERE booking_id=?",(booking_id,))
        elif action == "no_show" and current == "confirmed":
            if campus_now() < window_at(datetime.fromisoformat(trip["day"]).date(),
                                       trip["end_min"]+config.TRIP_BUFFER_MINUTES):
                raise ValueError("Wait until the journey window and waiting period have passed.")
            conn.execute("""UPDATE bookings SET state='no_show',driver_consent_at=NULL,rider_consent_at=NULL
                            WHERE id=?""",(booking_id,))
            conn.execute("DELETE FROM booking_phone_consents WHERE booking_id=?",(booking_id,))
            notify(conn,driver if user_id == rider else rider,f"no-show:{booking_id}","A participant recorded a no-show. You can submit a report for review.")
        else:
            raise ValueError("This action is unavailable in the current booking state.")
    return True


def expire(db_path=config.DB_PATH):
    now = campus_now()
    day, minute = now.date().isoformat(), now.hour*60+now.minute
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        overdue = conn.execute("""
            SELECT b.id,b.rider_id,t.driver_id FROM bookings b JOIN trips t ON t.id=b.trip_id
            WHERE b.state='accepted' AND b.confirm_by<=?
        """, (int(now.timestamp()),)).fetchall()
        for row in overdue:
            conn.execute("UPDATE bookings SET state='expired',driver_consent_at=NULL,rider_consent_at=NULL WHERE id=?",
                         (row["id"],))
            for recipient in (row["rider_id"], row["driver_id"]):
                notify(conn,recipient,f"confirm-expired:{row['id']}","A seat hold expired and the seat was released.")
        conn.execute("""UPDATE bookings SET state='expired',driver_consent_at=NULL,rider_consent_at=NULL
                        WHERE state='requested' AND EXISTS
                        (SELECT 1 FROM trips t WHERE t.id=bookings.trip_id AND (t.day<? OR (t.day=? AND t.end_min<=?)))""",
                     (day,day,minute))
        _close_unresolved(conn, now)


def group_options(driver, trip_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        conn.execute("BEGIN")
        trip = trip_record(conn,trip_id)
        if not trip or trip["driver_id"] != driver:
            raise PermissionError("Only this trip’s driver can review groups.")
        candidates = list(conn.execute("""SELECT b.*,p.alias FROM bookings b JOIN profiles p ON p.user_id=b.rider_id
                                     WHERE b.trip_id=? AND b.state='requested' ORDER BY b.id LIMIT 100""",(trip_id,)))
        ranked = []
        for row in candidates:
            fit = _booking_fit(conn,row,trip)
            if fit:
                ranked.append((row,fit))
        ranked.sort(key=lambda item:(-item[1][0],-item[1][1],item[0]["id"]))
        options = {}
        for seed, _ in islice(ranked, 12):
            chosen = [seed]
            for candidate, _ in ranked:
                if candidate["id"] != seed["id"] and _booking_fit(conn,candidate,trip,selected=chosen):
                    chosen.append(candidate)
            combined = list(participants(conn,trip_id)) + chosen
            start = max([trip["start_min"]] + [row["start_min"] for row in combined])
            end = min([trip["end_min"]] + [row["end_min"] for row in combined])
            key = tuple(sorted(row["id"] for row in chosen))
            options[key] = (tuple(row["alias"] for row in chosen),end-start)
        return [options[key] for key in sorted(options,key=lambda k:(-len(k),-options[k][1],k))[:3]]


def consent(user_id, booking_id, share, db_path=config.DB_PATH):
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row,trip = _check_pair(conn,user_id,booking_id)
        if not share:
            conn.execute("UPDATE bookings SET driver_consent_at=NULL,rider_consent_at=NULL WHERE id=?",(booking_id,))
        else:
            if row["state"] not in {"confirmed","boarded"} or blocked(conn,row["rider_id"],trip["driver_id"]):
                raise PermissionError("Contact sharing requires confirmation and an unblocked relationship.")
            require_eligible(conn,row["rider_id"])
            require_eligible(conn,trip["driver_id"])
            field = "rider_consent_at" if user_id == row["rider_id"] else "driver_consent_at"
            conn.execute(f"UPDATE bookings SET {field}=CURRENT_TIMESTAMP WHERE id=?",(booking_id,))


def shared_contact(user_id, booking_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        conn.execute("BEGIN")
        row,trip = _check_pair(conn,user_id,booking_id)
        if (row["state"] in {"confirmed","boarded"} and row["driver_consent_at"] and row["rider_consent_at"]
            and eligible(conn,row["rider_id"]) and eligible(conn,trip["driver_id"])
            and not blocked(conn,row["rider_id"],trip["driver_id"])):
            peer = trip["driver_id"] if user_id == row["rider_id"] else row["rider_id"]
            return conn.execute("SELECT email FROM contact_details WHERE user_id=?",(peer,)).fetchone()[0]
    return None


def my_journeys(user_id, *, page=0, db_path=config.DB_PATH):
    with database(db_path) as conn:
        rides = [dict(row) for row in conn.execute(TRIP_SELECT + """ WHERE t.driver_id=?
                ORDER BY t.day>=? DESC, CASE WHEN t.day>=? THEN t.day END, t.day DESC,t.start_min
                LIMIT 15 OFFSET ?""",(user_id,today().isoformat(),today().isoformat(),15*max(page,0)))]
        for ride in rides:
            ride["stop_ids"] = pickup_ids(conn, ride["id"])
            ride["has_boarded"] = bool(conn.execute(
                "SELECT 1 FROM bookings WHERE trip_id=? AND state='boarded'", (ride["id"],)
            ).fetchone())
        rows = conn.execute("""
            SELECT b.*, t.driver_id,t.day,t.direction,t.start_min AS trip_start,t.end_min AS trip_end,
                   EXISTS(SELECT 1 FROM booking_phone_consents pc WHERE pc.booking_id=b.id AND pc.user_id=?) AS phone_consented,
                   t.reconfirm,t.status AS trip_status,v.kind,v.model,v.colour,
                   s.name AS stop_name,rs.sequence AS pickup_sequence,
                   (SELECT count(*) FROM ride_stops route WHERE route.ride_id=t.id) AS pickup_stop_count,
                   c.name AS campus_name,CASE WHEN b.rider_id=? THEN driver.alias ELSE rider.alias END AS peer_alias
            FROM bookings b JOIN trips t ON t.id=b.trip_id JOIN vehicles v ON v.id=t.vehicle_id
            JOIN campus_stops s ON s.id=coalesce(b.pickup_stop_id,t.stop_id)
            LEFT JOIN ride_stops rs ON rs.ride_id=t.id AND rs.stop_id=s.id
            JOIN campus_stops c ON c.id=t.campus_id
            JOIN profiles driver ON driver.user_id=t.driver_id JOIN profiles rider ON rider.user_id=b.rider_id
            WHERE ? IN (t.driver_id,b.rider_id) ORDER BY t.day>=? DESC,t.day DESC,b.id DESC LIMIT 30 OFFSET ?
        """,(user_id,user_id,user_id,today().isoformat(),30*max(page,0))).fetchall()
    return rides,rows


def completed_counts(user_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        return {row["month"]:row["journeys"] for row in conn.execute("""
            SELECT substr(t.day,1,7) AS month,count(DISTINCT t.id) AS journeys
            FROM trips t JOIN bookings b ON b.trip_id=t.id
            WHERE b.state='completed' AND ? IN (t.driver_id,b.rider_id)
            GROUP BY month ORDER BY month
        """,(user_id,))}

