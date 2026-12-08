"""Commuter phone details and pairwise visibility after a ride is accepted."""

import config
from core.bookings import _check_pair, blocked
from core.campus import commuter
from core.contact import normalize_phone
from core.db import database
from core.security import eligible


def save_phone(user_id,value,db_path=config.DB_PATH):
    phone=normalize_phone(value)
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        commuter(conn,user_id)
        conn.execute("UPDATE contact_details SET phone=? WHERE user_id=?",(phone,user_id))
    return {"saved":bool(phone)}


def own_phone(user_id,db_path=config.DB_PATH):
    with database(db_path) as conn:
        commuter(conn,user_id)
        row=conn.execute("SELECT phone FROM contact_details WHERE user_id=?",(user_id,)).fetchone()
        return {"phone":row["phone"] if row else None}


def shared_phone(user_id,booking_id,db_path=config.DB_PATH):
    with database(db_path) as conn:
        row,trip=_check_pair(conn,user_id,booking_id)
        if row["state"] not in {"accepted","confirmed","boarded"}:
            return None
        peer=trip["driver_id"] if user_id==row["rider_id"] else row["rider_id"]
        if blocked(conn,user_id,peer) or not eligible(conn,user_id) or not eligible(conn,peer):
            return None
        result=conn.execute("SELECT phone FROM contact_details WHERE user_id=?",(peer,)).fetchone()
        return result["phone"] if result else None
