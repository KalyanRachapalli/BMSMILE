"""Campus roster, approved stops, commuter preferences and vehicle records."""

import csv
import io
import json
import math
import re
from contextlib import nullcontext
from datetime import date
from core.clock import epoch as time

import config
from core.auth import normalize_email
from core.db import database
from core.institutional_id import normalize_identity
from core.security import account, require_admin

CATEGORIES = {"student", "faculty", "staff"}
ROSTER_COLUMNS = ("identity_id", "email", "category", "active")


def text_field(value, label, maximum=80):
    value = value.strip()
    if not 1 <= len(value) <= maximum or not value.isprintable():
        raise ValueError(f"{label} must contain 1–{maximum} printable characters.")
    return value


def iso_day(value):
    raw = value.isoformat() if type(value) is date else value
    try:
        result = date.fromisoformat(raw)
    except (TypeError, ValueError):
        raise ValueError("Enter a date in YYYY-MM-DD format.") from None
    if result.isoformat() != raw:
        raise ValueError("Enter a date in YYYY-MM-DD format.")
    return raw


def roster_preview(content):
    if len(content.encode("utf-8")) > 512_000:
        raise ValueError("Roster files are limited to 512 KB.")
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")), strict=True)
    if tuple(reader.fieldnames or ()) != ROSTER_COLUMNS:
        raise ValueError("Use the CSV header identity_id,email,category,active.")
    identities, emails, result = set(), set(), []
    try:
        for number, row in enumerate(reader, 2):
            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("Incorrect number of fields.")
                identifier = normalize_identity(row["identity_id"])
                email = normalize_email(row["email"])
                category = row["category"].strip().lower()
                active = row["active"].strip()
                if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{2,31}", identifier):
                    raise ValueError("Invalid institutional ID.")
                if category not in CATEGORIES or active not in {"0", "1"}:
                    raise ValueError("Use student, faculty or staff and an active flag of 0 or 1.")
                if identifier in identities or email in emails:
                    raise ValueError("Duplicate ID or email.")
            except ValueError as error:
                raise ValueError(f"Row {number}: {error}") from None
            identities.add(identifier)
            emails.add(email)
            result.append((identifier, email, category, int(active)))
    except csv.Error:
        raise ValueError("The roster CSV is malformed.") from None
    if not result:
        raise ValueError("The roster file contains no records.")
    return tuple(result)


def import_roster(admin_id, content, db_path=config.DB_PATH):
    rows = roster_preview(content)
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        require_admin(conn, admin_id)
        for identifier, email, category, active in rows:
            conflicts = conn.execute("""SELECT identity_id,email FROM campus_roster
                                        WHERE upper(identity_id)=? OR email=?""", (identifier,email)).fetchall()
            if any(row["identity_id"] != identifier or row["email"] != email for row in conflicts):
                raise ValueError("An existing ID or email belongs to a different roster identity.")
            conn.execute("""INSERT INTO campus_roster VALUES (?,?,?,?)
                ON CONFLICT(identity_id) DO UPDATE SET category=excluded.category,active=excluded.active""",
                         (identifier,email,category,active))
            if not active:
                user = conn.execute("SELECT user_id FROM contact_details WHERE email=?", (email,)).fetchone()
                if user:
                    from core.trips import close_account_journeys
                    close_account_journeys(conn, user[0])
    return len(rows)


def save_stop(admin_id, name, zone_id, *, lat=None, lon=None, db_path=config.DB_PATH):
    name = text_field(name, "Stop name")
    if (lat is None) != (lon is None) or (lat is not None and not (-90 <= lat <= 90 and -180 <= lon <= 180)):
        raise ValueError("Supply both valid coordinates or leave both blank.")
    with database(db_path) as conn:
        require_admin(conn, admin_id)
        if zone_id is not None and not conn.execute("SELECT 1 FROM zones WHERE id=?", (zone_id,)).fetchone():
            raise ValueError("Choose a known residential zone.")
        duplicates = _stop_duplicates(conn,name,zone_id,lat,lon)
        if duplicates:
            names = ", ".join(row["name"] for row in duplicates[:3])
            raise ValueError(f"A similar stop already exists here: {names}. Select it or merge stops from the admin page.")
        return conn.execute("INSERT INTO campus_stops(name,zone_id,lat,lon,active) VALUES (?,?,?,?,1)",
                            (name,zone_id,lat,lon)).lastrowid


def set_stop_active(admin_id, stop_id, active, db_path=config.DB_PATH):
    with database(db_path) as conn:
        require_admin(conn, admin_id)
        return conn.execute("UPDATE campus_stops SET active=? WHERE id=?", (int(bool(active)),stop_id)).rowcount == 1


def add_commuter_stop(conn, user_id, name, zone_id):
    """Add a shared residential landmark within the caller's write transaction."""
    name = " ".join(text_field(name, "Pickup stop name").split())
    if not conn.execute("SELECT 1 FROM zones WHERE id=?", (zone_id,)).fetchone():
        raise ValueError("Choose a known residential zone.")
    existing = _stop_duplicates(conn,name,zone_id)
    if existing:
        if any(not row["active"] for row in existing):
            raise ValueError("A similar pickup stop is inactive. Choose an active stop or ask an administrator to merge it.")
        return existing[0]["id"]
    count = conn.execute("SELECT count(*) FROM campus_stops WHERE created_by=?", (user_id,)).fetchone()[0]
    if count >= 20:
        raise ValueError("You have added 20 pickup stops. Choose an existing stop.")
    return conn.execute("""
        INSERT INTO campus_stops (name, zone_id, community_added, created_by, active)
        VALUES (?, ?, 1, ?, 1)
    """, (name, zone_id, user_id)).lastrowid


def _canonical_stop_name(name):
    value = re.sub(r"[^a-z0-9]+", " ", name.casefold()).strip()
    value = re.sub(r"\s+(?:bmtc\s+)?(?:bus\s+)?(?:stop|stand|station)$", "", value)
    return " ".join(value.split())


def _distance_km(lat1, lon1, lat2, lon2):
    radians = math.radians
    dlat, dlon = radians(lat2-lat1), radians(lon2-lon1)
    value = math.sin(dlat/2)**2 + math.cos(radians(lat1))*math.cos(radians(lat2))*math.sin(dlon/2)**2
    return 6371 * 2 * math.asin(math.sqrt(value))


def _stop_duplicates(conn,name,zone_id,lat=None,lon=None):
    canonical = _canonical_stop_name(name)
    matches=[]
    for row in conn.execute("SELECT id,name,zone_id,lat,lon,active FROM campus_stops WHERE zone_id IS ? ORDER BY id",(zone_id,)):
        same_name = canonical and canonical == _canonical_stop_name(row["name"])
        near = (lat is not None and lon is not None and row["lat"] is not None and row["lon"] is not None
                and _distance_km(lat,lon,row["lat"],row["lon"]) <= 0.1)
        if same_name or near:
            matches.append({**dict(row),"match_reason":"name" if same_name else "within 100 m"})
    return matches


def stop_suggestions(user_id,name,zone_id,*,lat=None,lon=None,db_path=config.DB_PATH):
    name=text_field(name,"Stop name")
    if (lat is None) != (lon is None) or (lat is not None and not (-90 <= lat <= 90 and -180 <= lon <= 180)):
        raise ValueError("Supply both valid coordinates or leave both blank.")
    with database(db_path) as conn:
        commuter(conn,user_id)
        if not conn.execute("SELECT 1 FROM zones WHERE id=?",(zone_id,)).fetchone():
            raise ValueError("Choose a known residential zone.")
        return _stop_duplicates(conn,name,zone_id,lat,lon)[:10]


def merge_stops(admin_id,source_id,target_id,db_path=config.DB_PATH):
    if source_id==target_id:
        raise ValueError("Choose two different stops.")
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        require_admin(conn,admin_id)
        source=conn.execute("SELECT * FROM campus_stops WHERE id=?",(source_id,)).fetchone()
        target=conn.execute("SELECT * FROM campus_stops WHERE id=?",(target_id,)).fetchone()
        if not source or not target or not target["active"]:
            raise ValueError("Choose an existing source and an active target stop.")
        if source["zone_id"]!=target["zone_id"]:
            raise ValueError("Stops can be merged only within the same residential zone or campus-point type.")
        from core.trips import _save_ride_stops, _save_template_stops
        for ride in conn.execute("SELECT id FROM trips WHERE stop_id=? OR id IN (SELECT ride_id FROM ride_stops WHERE stop_id=?)",(source_id,source_id)).fetchall():
            route=[row[0] for row in conn.execute("SELECT stop_id FROM ride_stops WHERE ride_id=? ORDER BY sequence",(ride["id"],))]
            route=list(dict.fromkeys(target_id if item==source_id else item for item in route))
            _save_ride_stops(conn,ride["id"],route)
            if route:
                conn.execute("UPDATE trips SET stop_id=? WHERE id=?",(route[0],ride["id"]))
        for template in conn.execute("SELECT id FROM commute_templates WHERE stop_id=? OR id IN (SELECT template_id FROM template_stops WHERE stop_id=?)",(source_id,source_id)).fetchall():
            route=[row[0] for row in conn.execute("SELECT stop_id FROM template_stops WHERE template_id=? ORDER BY sequence",(template["id"],))]
            route=list(dict.fromkeys(target_id if item==source_id else item for item in route))
            _save_template_stops(conn,template["id"],route)
            if route:
                conn.execute("UPDATE commute_templates SET stop_id=? WHERE id=?",(route[0],template["id"]))
        for table,column in (("trips","campus_id"),("commute_templates","campus_id")):
            conn.execute(f"UPDATE {table} SET {column}=? WHERE {column}=?",(target_id,source_id))
        conn.execute("UPDATE bookings SET pickup_stop_id=? WHERE pickup_stop_id=?",(target_id,source_id))
        conn.execute("UPDATE commuter_preferences SET preferred_stop_id=? WHERE preferred_stop_id=?",(target_id,source_id))
        conn.execute("UPDATE commuter_preferences SET preferred_campus_id=? WHERE preferred_campus_id=?",(target_id,source_id))
        for saved in conn.execute("SELECT id,criteria FROM web_saved_searches").fetchall():
            try:
                criteria=json.loads(saved["criteria"])
            except (TypeError,json.JSONDecodeError):
                continue
            changed=False
            if isinstance(criteria,dict):
                for key in ("stop_id","campus_id"):
                    if criteria.get(key)==source_id:
                        criteria[key]=target_id
                        changed=True
            if changed:
                conn.execute("UPDATE web_saved_searches SET criteria=? WHERE id=?",(json.dumps(criteria,separators=(",",":")),saved["id"]))
        conn.execute("UPDATE campus_stops SET active=0 WHERE id=?",(source_id,))
        conn.execute("""INSERT INTO stop_merges(source_stop_id,target_stop_id,admin_id,source_name,target_name)
                        VALUES (?,?,?,?,?)""",(source_id,target_id,admin_id,source["name"],target["name"]))
        return True


def stops(db_path=config.DB_PATH, *, admin_id=None, include_community=True):
    with database(db_path) as conn:
        if admin_id is not None:
            require_admin(conn, admin_id)
        return conn.execute("""
            SELECT s.id,s.name,s.zone_id,s.lat,s.lon,s.active,s.community_added,z.name AS zone_name
            FROM campus_stops s LEFT JOIN zones z ON z.id=s.zone_id
            WHERE (s.active=1 OR ? IS NOT NULL) AND (s.community_added=0 OR ?)
            ORDER BY s.community_added,s.name,s.id
        """, (admin_id, include_community)).fetchall()


def commuter(conn, user_id):
    row = account(conn, user_id)
    if not row or row["account_role"] != "commuter" or row["inactive"] or (row["restriction_until"] or 0) > int(time()):
        raise PermissionError("An active commuter account is required.")
    return row


def preferences(user_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        commuter(conn, user_id)
        return conn.execute("SELECT * FROM commuter_preferences WHERE user_id=?", (user_id,)).fetchone()


def save_preferences(user_id, role, weekdays, vehicle_kind, wait_minutes, no_smoking, preferred_stop_id,
                     db_path=config.DB_PATH, *, preferred_campus_id=None, preferred_detour_km=None, connection=None):
    if role not in {"driver","rider","both"} or type(weekdays) is not int or not 1 <= weekdays <= 127:
        raise ValueError("Choose a commute role and at least one weekday.")
    if vehicle_kind not in {None,"car","bike"} or type(wait_minutes) is not int or not 0 <= wait_minutes <= 60:
        raise ValueError("Choose a valid vehicle preference and waiting period.")
    if preferred_detour_km is not None and not 0 <= preferred_detour_km <= 30:
        raise ValueError("Choose a detour limit between 0 and 30 km.")
    with (database(db_path) if connection is None else nullcontext(connection)) as conn:
        commuter(conn, user_id)
        if preferred_stop_id is not None and not conn.execute("""
            SELECT 1 FROM campus_stops s JOIN profiles p ON p.zone_id=s.zone_id
            WHERE p.user_id=? AND s.id=? AND s.active=1
        """, (user_id,preferred_stop_id)).fetchone():
            raise ValueError("Choose an active pickup stop in your residential zone.")
        if preferred_campus_id is not None and not conn.execute(
            "SELECT 1 FROM campus_stops WHERE id=? AND active=1 AND zone_id IS NULL", (preferred_campus_id,)
        ).fetchone():
            raise ValueError("Choose an approved campus point.")
        conn.execute("""INSERT INTO commuter_preferences (
                            user_id,role,weekdays,vehicle_kind,wait_minutes,no_smoking,
                            preferred_stop_id,preferred_campus_id,preferred_detour_km
                        ) VALUES (?,?,?,?,?,?,?,?,?)
                        ON CONFLICT(user_id) DO UPDATE SET role=excluded.role,weekdays=excluded.weekdays,
                        vehicle_kind=excluded.vehicle_kind,wait_minutes=excluded.wait_minutes,
                        no_smoking=excluded.no_smoking,preferred_stop_id=excluded.preferred_stop_id,
                        preferred_campus_id=excluded.preferred_campus_id,
                        preferred_detour_km=excluded.preferred_detour_km""",
                     (user_id,role,weekdays,vehicle_kind,wait_minutes,int(bool(no_smoking)),
                      preferred_stop_id,preferred_campus_id,preferred_detour_km))


def add_vehicle(user_id, kind, model, colour, registration, seats, fuel, mileage, db_path=config.DB_PATH):
    model, colour = text_field(model, "Vehicle model"), text_field(colour, "Vehicle colour", 32)
    registration = re.sub(r"[ -]", "", registration.strip().upper())
    if not re.fullmatch(r"[A-Z0-9]{5,20}", registration):
        raise ValueError("Enter a vehicle registration identifier.")
    if kind not in {"car","bike"} or type(seats) is not int or not 1 <= seats <= (1 if kind == "bike" else 8):
        raise ValueError("Enter permitted passenger capacity, excluding the driver. Bikes allow one passenger.")
    if fuel not in config.FUEL_PRICE_INR_PER_LITRE or not math.isfinite(mileage) or not 0 < mileage <= 200:
        raise ValueError("Choose a supported fuel and positive, finite mileage.")
    with database(db_path) as conn:
        commuter(conn, user_id)
        row = conn.execute("""INSERT INTO vehicles(owner_id,kind,model,colour,registration,passenger_capacity,fuel,mileage)
                              VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(owner_id,registration) DO NOTHING""",
                           (user_id,kind,model,colour,registration,seats,fuel,mileage))
        if row.rowcount != 1:
            raise ValueError("This vehicle is already recorded.")
        return row.lastrowid


def vehicles(user_id, *, review=False, db_path=config.DB_PATH):
    with database(db_path) as conn:
        if review:
            require_admin(conn, user_id)
            return conn.execute("""SELECT id,owner_id,kind,model,colour,passenger_capacity,vehicle_review_until,
                                   licence_review_until,active FROM vehicles ORDER BY id DESC LIMIT 100""").fetchall()
        commuter(conn, user_id)
        return conn.execute("SELECT * FROM vehicles WHERE owner_id=? ORDER BY id DESC", (user_id,)).fetchall()


def review_vehicle(admin_id, vehicle_id, vehicle_until=None, licence_until=None, db_path=config.DB_PATH):
    vehicle_until = iso_day(vehicle_until) if vehicle_until else None
    licence_until = iso_day(licence_until) if licence_until else None
    with database(db_path) as conn:
        require_admin(conn, admin_id)
        return conn.execute("UPDATE vehicles SET vehicle_review_until=?,licence_review_until=? WHERE id=?",
                            (vehicle_until,licence_until,vehicle_id)).rowcount == 1

