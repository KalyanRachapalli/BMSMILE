"""Optional account phone details and independent per-booking mutual consent."""

import re

import config
from core.bookings import _check_pair, blocked
from core.campus import commuter
from core.clock import epoch
from core.db import database
from core.security import eligible, require_eligible


def normalize_phone(value):
    if value is None or not value.strip():
        return None
    compact=re.sub(r"[\s().-]", "", value)
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}",compact):
        raise ValueError("Enter an international phone number, for example +919876543210.")
    return compact


def save_phone(user_id,value,db_path=config.DB_PATH):
    phone=normalize_phone(value)
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        commuter(conn,user_id)
        conn.execute("UPDATE contact_details SET phone=? WHERE user_id=?",(phone,user_id))
        conn.execute("DELETE FROM booking_phone_consents WHERE user_id=?",(user_id,))
    return {"saved":bool(phone)}


def own_phone(user_id,db_path=config.DB_PATH):
    with database(db_path) as conn:
        commuter(conn,user_id)
        row=conn.execute("SELECT phone FROM contact_details WHERE user_id=?",(user_id,)).fetchone()
        return {"phone":row["phone"] if row else None}


def consent(user_id,booking_id,share,db_path=config.DB_PATH):
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row,trip=_check_pair(conn,user_id,booking_id)
        if not share:
            conn.execute("DELETE FROM booking_phone_consents WHERE booking_id=? AND user_id=?",(booking_id,user_id))
            return True
        if row["state"] not in {"confirmed","boarded"}:
            raise ValueError("Phone sharing is available only for a confirmed journey.")
        peer=trip["driver_id"] if user_id==row["rider_id"] else row["rider_id"]
        require_eligible(conn,user_id)
        require_eligible(conn,peer)
        if blocked(conn,user_id,peer):
            raise PermissionError("Phone sharing is unavailable for this relationship.")
        phone=conn.execute("SELECT phone FROM contact_details WHERE user_id=?",(user_id,)).fetchone()
        if not phone or not phone["phone"]:
            raise ValueError("Save your phone number in Account settings before sharing it.")
        conn.execute("INSERT INTO booking_phone_consents(booking_id,user_id,consented_at) VALUES (?,?,?) "
                     "ON CONFLICT(booking_id,user_id) DO UPDATE SET consented_at=excluded.consented_at",
                     (booking_id,user_id,epoch()))
        return True


def shared_phone(user_id,booking_id,db_path=config.DB_PATH):
    with database(db_path) as conn:
        row,trip=_check_pair(conn,user_id,booking_id)
        if row["state"] not in {"confirmed","boarded"}:
            return None
        peer=trip["driver_id"] if user_id==row["rider_id"] else row["rider_id"]
        if (blocked(conn,user_id,peer) or not eligible(conn,user_id) or not eligible(conn,peer)
            or conn.execute("SELECT count(*) FROM booking_phone_consents WHERE booking_id=? AND user_id IN (?,?)",
                            (booking_id,user_id,peer)).fetchone()[0]!=2):
            return None
        result=conn.execute("SELECT phone FROM contact_details WHERE user_id=?",(peer,)).fetchone()
        return result["phone"] if result else None
