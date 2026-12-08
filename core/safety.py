"""Restricted safety operations and manually recorded settlement state."""

import argparse
import hmac
import re
import secrets
from datetime import date
from core.clock import epoch as time

import config
from core.bookings import _check_pair, blocked
from core.campus import commuter, text_field
from core.clock import window_at
from core.db import database
from core.security import digest, require_admin, require_eligible
from core.trips import campus_now, close_account_journeys, notify

CATEGORIES = ("Unsafe driving","Harassment","No-show","Vehicle mismatch","Fake profile","Payment dispute","Other concern")
OUTCOMES = {
    "submitted":{"under_review","referred","closed"},
    "under_review":{"resolved","referred","closed"},
    "referred":{"under_review","resolved","closed"},
}


def set_block(actor, peer, enabled=True, db_path=config.DB_PATH):
    if actor == peer:
        raise ValueError("Choose another commuter.")
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        commuter(conn,actor)
        if not enabled:
            conn.execute("DELETE FROM blocks WHERE blocker_id=? AND blocked_id=?",(actor,peer))
            return
        if not conn.execute("SELECT 1 FROM users WHERE id=? AND account_role='commuter'",(peer,)).fetchone():
            raise ValueError("Commuter unavailable.")
        conn.execute("INSERT OR IGNORE INTO blocks VALUES (?,?)",(actor,peer))
        conn.execute("""UPDATE match_requests SET status='rejected',requester_accepted_at=NULL,recipient_accepted_at=NULL
                        WHERE min(requester_id,recipient_id)=? AND max(requester_id,recipient_id)=?""",tuple(sorted((actor,peer))))
        conn.execute("""UPDATE bookings SET driver_consent_at=NULL,rider_consent_at=NULL,
                        state=CASE WHEN state IN ('requested','accepted') THEN 'cancelled' ELSE state END
                        WHERE (rider_id=? AND trip_id IN (SELECT id FROM trips WHERE driver_id=?)) OR
                              (rider_id=? AND trip_id IN (SELECT id FROM trips WHERE driver_id=?))""",
                     (actor,peer,peer,actor))
        conn.execute("""DELETE FROM booking_phone_consents WHERE booking_id IN (
                       SELECT b.id FROM bookings b JOIN trips t ON t.id=b.trip_id
                       WHERE b.rider_id IN (?,?) AND t.driver_id IN (?,?))""",(actor,peer,actor,peer))


def block_booking(actor, booking_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        row,trip = _check_pair(conn,actor,booking_id)
        peer = row["rider_id"] if actor == trip["driver_id"] else trip["driver_id"]
    set_block(actor,peer,db_path=db_path)


def block_list(actor, db_path=config.DB_PATH):
    with database(db_path) as conn:
        commuter(conn,actor)
        return conn.execute("""SELECT b.blocked_id,coalesce(p.alias,'Commuter') FROM blocks b
                               LEFT JOIN profiles p ON p.user_id=b.blocked_id WHERE b.blocker_id=?""",(actor,)).fetchall()


def _boarding_window(trip):
    now = campus_now()
    day = date.fromisoformat(trip["day"])
    return (window_at(day,trip["start_min"]-config.TRIP_BUFFER_MINUTES)
            <= now <= window_at(day,trip["end_min"]+config.TRIP_BUFFER_MINUTES))


def issue_boarding(rider, booking_id, db_path=config.DB_PATH):
    now = int(time())
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row,trip = _check_pair(conn,rider,booking_id)
        if rider != row["rider_id"] or row["state"] != "confirmed" or trip["reconfirm"] or not _boarding_window(trip):
            raise ValueError("Only the rider can generate a code near the confirmed trip window.")
        require_eligible(conn,rider)
        require_eligible(conn,trip["driver_id"])
        if blocked(conn,rider,trip["driver_id"]):
            raise PermissionError("Boarding is unavailable for this relationship.")
        previous = conn.execute("SELECT expires_at FROM boarding_codes WHERE booking_id=?",(booking_id,)).fetchone()
        if previous and previous[0] > now:
            raise ValueError("A boarding code was already issued. Wait for it to expire before requesting another.")
        code = f"{secrets.randbelow(1_000_000):06d}"
        expiry = now + 900
        conn.execute("""INSERT INTO boarding_codes VALUES (?,?,?,0) ON CONFLICT(booking_id)
                        DO UPDATE SET digest=excluded.digest,expires_at=excluded.expires_at,attempts=0""",
                     (booking_id,digest(f"boarding:{booking_id}",code,expiry),expiry))
        return code


def confirm_boarding(driver, booking_id, code, db_path=config.DB_PATH):
    now = int(time())
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row,trip = _check_pair(conn,driver,booking_id)
        if driver != trip["driver_id"] or row["state"] != "confirmed" or trip["reconfirm"] or not _boarding_window(trip):
            return False
        if blocked(conn,driver,row["rider_id"]):
            return False
        require_eligible(conn,driver)
        require_eligible(conn,row["rider_id"])
        issued = conn.execute("SELECT * FROM boarding_codes WHERE booking_id=?",(booking_id,)).fetchone()
        if not issued or issued["attempts"] >= 5 or issued["expires_at"] <= now:
            return False
        expected = digest(f"boarding:{booking_id}",code.strip(),issued["expires_at"])
        if not hmac.compare_digest(issued["digest"],expected):
            conn.execute("UPDATE boarding_codes SET attempts=attempts+1 WHERE booking_id=?",(booking_id,))
            return False
        conn.execute("DELETE FROM boarding_codes WHERE booking_id=?",(booking_id,))
        conn.execute("UPDATE bookings SET state='boarded',boarded_at=? WHERE id=?",
                     (int(campus_now().timestamp()),booking_id))
        notify(conn,row["rider_id"],f"boarded:{booking_id}","Your driver confirmed boarding.")
        return True


def arrive(actor, booking_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row,trip = _check_pair(conn,actor,booking_id)
        if row["state"] != "boarded":
            raise ValueError("Only a boarded journey can be marked as arrived.")
        conn.execute("INSERT OR IGNORE INTO trip_arrivals (booking_id,user_id) VALUES (?,?)",(booking_id,actor))
        count = conn.execute("SELECT count(*) FROM trip_arrivals WHERE booking_id=?",(booking_id,)).fetchone()[0]
        if count == 2:
            conn.execute("UPDATE bookings SET state='completed' WHERE id=?",(booking_id,))
            conn.execute("DELETE FROM booking_phone_consents WHERE booking_id=?",(booking_id,))
            notify(conn,row["rider_id"],f"complete:{booking_id}","Both participants confirmed arrival.")
            notify(conn,trip["driver_id"],f"complete:{booking_id}","Both participants confirmed arrival.")
        return count == 2


def report(actor, booking_id, category, description, db_path=config.DB_PATH):
    description = text_field(description,"Report description",1000)
    if category not in CATEGORIES or re.search(r"\S+@\S+", description):
        raise ValueError("Choose a report category and omit email addresses from the description.")
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row,trip = _check_pair(conn,actor,booking_id)
        subject = row["rider_id"] if actor == trip["driver_id"] else trip["driver_id"]
        if conn.execute("SELECT 1 FROM reports WHERE reporter_id=? AND booking_id=? AND category=? AND state IN ('submitted','under_review','referred')",
                        (actor,booking_id,category)).fetchone():
            raise ValueError("An active report in this category already exists.")
        return conn.execute("""INSERT INTO reports(booking_id,reporter_id,subject_id,category,description)
                               VALUES (?,?,?,?,?)""",(booking_id,actor,subject,category,description)).lastrowid


def _moderator(conn, actor):
    require_admin(conn,actor)
    if not conn.execute("SELECT 1 FROM moderators WHERE user_id=?",(actor,)).fetchone():
        raise PermissionError("Restricted moderation access is required.")


def report_queue(actor, db_path=config.DB_PATH):
    with database(db_path) as conn:
        _moderator(conn,actor)
        return conn.execute("""SELECT id,booking_id,category,description,state,created_at FROM reports
                               ORDER BY id DESC LIMIT 100""").fetchall()


def moderate(actor, report_id, state, outcome, *, restrict_days=0, db_path=config.DB_PATH):
    outcome = text_field(outcome,"Review outcome",500)
    if not 0 <= restrict_days <= 30 or (restrict_days and state != "resolved"):
        raise ValueError("A reviewed restriction can be recorded for up to 30 days.")
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        _moderator(conn,actor)
        row = conn.execute("SELECT * FROM reports WHERE id=?",(report_id,)).fetchone()
        if not row or state not in OUTCOMES.get(row["state"],set()):
            raise ValueError("Choose a valid moderation status.")
        conn.execute("UPDATE reports SET state=? WHERE id=?",(state,report_id))
        conn.execute("INSERT INTO moderation_events (report_id,actor_id,action,outcome) VALUES (?,?,?,?)",
                     (report_id,actor,state,outcome))
        if restrict_days and row["subject_id"]:
            conn.execute("""INSERT INTO account_security (user_id,restriction_until) VALUES (?,?)
                            ON CONFLICT(user_id) DO UPDATE SET restriction_until=max(restriction_until,excluded.restriction_until)""",
                         (row["subject_id"],int(time())+86400*restrict_days))
            notify(conn,row["subject_id"],f"restriction:{report_id}","A moderator recorded an account restriction after review.")
            close_account_journeys(conn,row["subject_id"])


def rate(actor, booking_id, score, db_path=config.DB_PATH):
    if type(score) is not int or not 1 <= score <= 5:
        raise ValueError("Choose a rating from one to five.")
    with database(db_path) as conn:
        row,trip = _check_pair(conn,actor,booking_id)
        if row["state"] != "completed":
            raise ValueError("Ratings are available after both participants complete the journey.")
        result = conn.execute("INSERT OR IGNORE INTO ratings VALUES (?,?,?)",(booking_id,actor,score))
        return result.rowcount == 1


def settlement(actor, booking_id, action, method=None, db_path=config.DB_PATH):
    if not config.PAYMENT_RECORDING_ENABLED:
        raise PermissionError("Manual settlement recording is disabled.")
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row,trip = _check_pair(conn,actor,booking_id)
        if row["state"] != "completed":
            raise ValueError("Settlement is available after completion.")
        record = conn.execute("SELECT * FROM settlements WHERE booking_id=?",(booking_id,)).fetchone()
        if action == "payer_marked" and not record and actor == row["rider_id"] and method in {"cash","upi"}:
            conn.execute("INSERT INTO settlements (booking_id,method,state) VALUES (?,?,?)",(booking_id,method,action))
        elif record and record["state"] == "payer_marked" and ((action == "receipt_confirmed" and actor == trip["driver_id"]) or action == "disputed"):
            conn.execute("UPDATE settlements SET state=?,updated_at=CURRENT_TIMESTAMP WHERE booking_id=?",(action,booking_id))
        else:
            raise ValueError("That settlement transition is unavailable.")
        peer = row["rider_id"] if actor == trip["driver_id"] else trip["driver_id"]
        notify(conn,peer,f"settlement:{booking_id}:{action}","A participant updated the manually reported settlement status.")


def settlement_status(actor, booking_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        _check_pair(conn,actor,booking_id)
        return conn.execute("SELECT method,state FROM settlements WHERE booking_id=?",(booking_id,)).fetchone()


def inbox(user_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        return conn.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 50",(user_id,)).fetchall()


def mark_inbox_read(user_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        conn.execute("UPDATE notifications SET read_at=CURRENT_TIMESTAMP WHERE user_id=? AND read_at IS NULL",(user_id,))


def main():
    parser = argparse.ArgumentParser(description="Grant restricted moderation access to an existing administrator.")
    parser.add_argument("admin_id", type=int)
    args = parser.parse_args()
    with database() as conn:
        require_admin(conn,args.admin_id)
        conn.execute("INSERT OR IGNORE INTO moderators VALUES (?)",(args.admin_id,))
    print("Restricted moderation access granted.")


if __name__ == "__main__":
    main()

