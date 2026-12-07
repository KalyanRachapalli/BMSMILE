"""Account lifecycle and verification. All security timestamps are Unix UTC seconds."""

import hashlib
import hmac
import os
import secrets
import smtplib
import ssl
from email.message import EmailMessage
from core.clock import epoch as time

import config
from core.auth import _password_matches, new_password_hash, normalize_email
from core.db import database


def secret() -> bytes:
    value = os.environ.get("BMSMILES_SECRET", "").encode()
    if len(value) < 32:
        raise ValueError("Set BMSMILES_SECRET to at least 32 random bytes before issuing codes.")
    return value


def digest(context: str, code: str, issued: int) -> str:
    return hmac.new(secret(), f"{context}:{issued}:{code}".encode(), hashlib.sha256).hexdigest()


def account(conn, user_id):
    return conn.execute("""
        SELECT u.id AS account_id, u.account_role, u.password_hash, s.*, c.email AS college_email,
               r.category, coalesce(r.active,0) AS roster_active
        FROM users u LEFT JOIN account_security s ON s.user_id=u.id
        JOIN contact_details c ON c.user_id=u.id
        LEFT JOIN campus_roster r ON r.email=c.email WHERE u.id=?
    """, (user_id,)).fetchone()


def require_admin(conn, user_id):
    record = account(conn, user_id)
    if not record or record["account_role"] != "admin" or record["inactive"] or (record["restriction_until"] or 0) > int(time()):
        raise PermissionError("An active administrator account is required.")


def eligible(conn, user_id):
    record = account(conn, user_id)
    if not (record and record["account_role"] == "commuter" and not record["inactive"]
            and (record["restriction_until"] or 0) <= int(time()) and record["roster_active"]):
        return False
    synthetic = is_synthetic(conn)
    verification = (config.DEMO_MODE and record["demo_verified_at"]) if synthetic else (
        config.REAL_TRIPS_ENABLED and record["email_verified_at"] and record["adult_attested_at"]
    )
    return bool(verification and conn.execute("SELECT 1 FROM profiles WHERE user_id=?", (user_id,)).fetchone())


def require_eligible(conn, user_id):
    if not eligible(conn, user_id):
        raise PermissionError("Complete your profile, verification and active campus roster membership first.")


def is_synthetic(conn):
    return conn.execute("SELECT 1 FROM app_metadata WHERE key='dataset' AND value='synthetic'").fetchone() is not None


def attest_adult(user_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        row = account(conn,user_id)
        if not row or row["account_role"] != "commuter" or row["inactive"]:
            raise PermissionError("An active commuter account is required.")
        conn.execute("""INSERT INTO account_security(user_id,adult_attested_at) VALUES (?,?)
                        ON CONFLICT(user_id) DO UPDATE SET adult_attested_at=coalesce(adult_attested_at,excluded.adult_attested_at)""",
                     (user_id,int(time())))


def session_epoch(user_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        row = account(conn, user_id)
        return (row["session_epoch"] or 0) if row and not row["inactive"] else None


def change_account(user_id, password, *, new_password=None, deactivate=False, db_path=config.DB_PATH):
    if deactivate == (new_password is not None):
        raise ValueError("Choose a password change or account deactivation.")
    replacement = new_password_hash(new_password) if new_password is not None else None
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = account(conn, user_id)
        if not row or row["inactive"] or not _password_matches(password, row["password_hash"]):
            return False
        if deactivate and row["account_role"] != "commuter":
            raise PermissionError("Admin deactivation requires local account management.")
        if replacement:
            conn.execute("UPDATE users SET password_hash=? WHERE id=?", (replacement, user_id))
        conn.execute("""INSERT INTO account_security (user_id,session_epoch,inactive) VALUES (?,1,?)
                        ON CONFLICT(user_id) DO UPDATE SET session_epoch=session_epoch+1,inactive=excluded.inactive""",
                     (user_id, int(deactivate)))
        if deactivate:
            from core.trips import close_account_journeys
            close_account_journeys(conn, user_id)
        conn.execute("DELETE FROM verification_codes WHERE user_id=?", (user_id,))
        return True


def smtp_configured():
    return all(os.environ.get(key) for key in ("BMSMILES_SMTP_HOST", "BMSMILES_SMTP_FROM"))


def smtp_deliver(email, code):
    deliver_email(email, "Your BMSMiles code", f"Your BMSMiles code is {code}. It expires in 15 minutes.")


def deliver_email(email, subject, body):
    if not smtp_configured():
        raise ValueError("SMTP delivery is not configured.")
    message = EmailMessage()
    message["From"] = os.environ["BMSMILES_SMTP_FROM"]
    message["To"] = email
    message["Subject"] = subject
    message.set_content(body)
    context = ssl.create_default_context()
    port = int(os.environ.get("BMSMILES_SMTP_PORT", "465"))
    with smtplib.SMTP_SSL(os.environ["BMSMILES_SMTP_HOST"], port, timeout=10, context=context) as smtp:
        username = os.environ.get("BMSMILES_SMTP_USER")
        if username:
            smtp.login(username, os.environ["BMSMILES_SMTP_PASSWORD"])
        smtp.send_message(message)


def console_deliver(_email, code):
    """Write only to the controlling terminal, rather than redirected logs."""
    with open("CONOUT$" if os.name == "nt" else "/dev/tty", "w", encoding="utf-8") as terminal:
        terminal.write(f"BMSMiles synthetic demo code: {code}\n")


def issue(user_id, provider, *, purpose="email", demo_delivery=console_deliver,
          smtp_delivery=smtp_deliver, db_path=config.DB_PATH):
    if purpose not in {"email", "recovery"}:
        raise ValueError("Unknown verification purpose.")
    if provider == "demo" and (not config.DEMO_MODE or purpose != "email"):
        raise PermissionError("Console verification is limited to synthetic demo accounts.")
    if provider not in {"demo", "smtp"}:
        raise ValueError("Choose a configured verification provider.")
    if provider == "smtp" and smtp_delivery is smtp_deliver and not smtp_configured():
        raise ValueError("SMTP delivery is not configured.")
    limit = int(os.environ.get("BMSMILES_CODES_PER_HOUR", "5"))
    if not 1 <= limit <= 60:
        raise ValueError("Set an hourly issuance limit between 1 and 60.")
    now = int(time())
    code = f"{secrets.randbelow(1_000_000):06d}"
    fingerprint = digest(f"account:{user_id}:{purpose}:{provider}", code, now)
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = account(conn, user_id)
        if provider == "demo" and not is_synthetic(conn):
            raise PermissionError("Demo codes require a marked synthetic database.")
        if not row or row["inactive"] or (purpose == "recovery" and not row["email_verified_at"]):
            return False
        recent = conn.execute("""SELECT max(issued_at),count(*) FROM verification_issuance
                                 WHERE user_id=? AND issued_at>?""", (user_id, now - 3600)).fetchone()
        if (recent[0] is not None and now - recent[0] < 60) or recent[1] >= limit:
            raise ValueError("Please wait before requesting another code.")
        conn.execute("DELETE FROM verification_issuance WHERE issued_at<=?", (now - 3600,))
        conn.execute("INSERT INTO verification_issuance (user_id,issued_at) VALUES (?,?)", (user_id,now))
        conn.execute("""INSERT INTO verification_codes VALUES (?,?,?,0,?,?)
                        ON CONFLICT(user_id) DO UPDATE SET digest=excluded.digest,issued_at=excluded.issued_at,
                        attempts=0,purpose=excluded.purpose,provider=excluded.provider""",
                     (user_id, fingerprint, now, purpose, provider))
        email = conn.execute("SELECT email FROM contact_details WHERE user_id=?", (user_id,)).fetchone()[0]
    try:
        (demo_delivery if provider == "demo" else smtp_delivery)(email, code)
    except (OSError, smtplib.SMTPException, ValueError, KeyError):
        with database(db_path) as conn:
            conn.execute("DELETE FROM verification_codes WHERE user_id=? AND digest=?", (user_id,fingerprint))
        raise ValueError("The configured provider could not deliver a code.") from None
    return True


def redeem(user_id, code, *, new_password=None, db_path=config.DB_PATH):
    purpose = "recovery" if new_password is not None else "email"
    now = int(time())
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM verification_codes WHERE user_id=? AND purpose=?", (user_id,purpose)).fetchone()
        status = account(conn, user_id)
        if not row or not status or status["inactive"] or row["attempts"] >= 5 or now - row["issued_at"] >= 900:
            return False
        expected = digest(f"account:{user_id}:{purpose}:{row['provider']}", code.strip(), row["issued_at"])
        if not hmac.compare_digest(expected, row["digest"]):
            conn.execute("UPDATE verification_codes SET attempts=attempts+1 WHERE user_id=?", (user_id,))
            return False
        replacement = new_password_hash(new_password) if new_password is not None else None
        conn.execute("DELETE FROM verification_codes WHERE user_id=?", (user_id,))
        conn.execute("INSERT OR IGNORE INTO account_security (user_id) VALUES (?)", (user_id,))
        if replacement:
            conn.execute("UPDATE users SET password_hash=? WHERE id=?", (replacement,user_id))
            conn.execute("""UPDATE account_security SET failed_logins=0,locked_until=0,
                            session_epoch=session_epoch+1 WHERE user_id=?""", (user_id,))
        elif row["provider"] == "smtp":
            conn.execute("UPDATE account_security SET email_verified_at=? WHERE user_id=?", (now,user_id))
        elif config.DEMO_MODE and is_synthetic(conn):
            conn.execute("UPDATE account_security SET demo_verified_at=? WHERE user_id=?", (now,user_id))
        else:
            return False
        return True


def recovery_user(email, db_path=config.DB_PATH):
    try:
        email = normalize_email(email)
    except ValueError:
        return None
    with database(db_path) as conn:
        row = conn.execute("""SELECT c.user_id FROM contact_details c JOIN account_security s ON s.user_id=c.user_id
                             WHERE c.email=? AND s.email_verified_at IS NOT NULL AND s.inactive=0""", (email,)).fetchone()
        return row[0] if row else None

