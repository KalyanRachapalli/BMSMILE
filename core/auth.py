"""College-domain registration, local admin provisioning, and account deletion."""

import argparse
import re
from getpass import getpass
from pathlib import Path
from core.clock import epoch as time

import bcrypt

from config import COLLEGE_EMAIL_DOMAIN, DB_PATH
from core.contact import normalize_phone
from core.db import database, initialize_database

MIN_PASSWORD_LENGTH = 10
MAX_PASSWORD_BYTES = 72
LOCAL_PART = re.compile(r"[A-Za-z0-9_+\-]+(?:\.[A-Za-z0-9_+\-]+)*", re.ASCII)
DUMMY_HASH = bcrypt.hashpw(b"bmsmiles dummy comparison", bcrypt.gensalt())
COMMON_PASSWORDS = {"password123", "1234567890", "12345678910", "qwerty12345",
                    "password1234", "123456789012", "qwertyuiop", "iloveyou123",
                    "admin12345", "letmein123", "password1!", "welcome123",
                    "administrator", "123456789a"}


def new_password_hash(password: str) -> bytes:
    encoded = password.encode("utf-8")
    if len(password) < MIN_PASSWORD_LENGTH or len(encoded) > MAX_PASSWORD_BYTES:
        raise ValueError(f"Use at least {MIN_PASSWORD_LENGTH} characters and at most {MAX_PASSWORD_BYTES} UTF-8 bytes.")
    if password.strip().casefold() in COMMON_PASSWORDS:
        raise ValueError("Choose a less common password or a longer passphrase.")
    return bcrypt.hashpw(encoded, bcrypt.gensalt())


def normalize_email(email: str) -> str:
    """Require the exact configured domain and use a single login spelling."""
    expected_domain = COLLEGE_EMAIL_DOMAIN.strip().lower()
    local, separator, domain = email.strip().lower().rpartition("@")
    if (
        not separator
        or domain != expected_domain
        or len(local) > 64
        or not LOCAL_PART.fullmatch(local)
    ):
        raise ValueError(f"Enter your @{expected_domain} college email.")
    return f"{local}@{domain}"


def register_commuter(
    email: str, password: str, consent: bool, db_path: Path = DB_PATH, *, phone: str
) -> int:
    return _register_account(email, password, consent, "commuter", db_path, phone=phone)


def create_admin(
    email: str, password: str, consent: bool, db_path: Path = DB_PATH
) -> int:
    """Provision an admin from the local terminal or synthetic data generator."""
    return _register_account(email, password, consent, "admin", db_path)


def _register_account(email: str, password: str, consent: bool, role: str, db_path: Path,
                      *, phone: str | None = None) -> int:
    if not consent:
        raise ValueError("Confirm the privacy notice before creating an account.")
    email = normalize_email(email)
    phone = normalize_phone(phone) if phone is not None else None
    password_hash = new_password_hash(password)

    with database(db_path) as conn:
        # If the email is already registered, both inserts roll back.
        user_id = conn.execute(
            """
            INSERT INTO users (password_hash, account_role, privacy_consented_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            """,
            (password_hash, role),
        ).lastrowid
        contact = conn.execute(
            "INSERT INTO contact_details (user_id, email, phone) VALUES (?, ?, ?) ON CONFLICT (email) DO NOTHING",
            (user_id, email, phone),
        )
        if contact.rowcount == 0:
            raise ValueError("An account already exists for this email. Sign in to continue.")
        conn.execute("INSERT INTO policy_acceptances (user_id, version) VALUES (?, 'privacy-1')", (user_id,))
    return user_id


def _password_matches(password: str, password_hash: bytes) -> bool:
    password_bytes = password.encode("utf-8")
    return 0 < len(password_bytes) <= MAX_PASSWORD_BYTES and bcrypt.checkpw(password_bytes, password_hash)


def authenticate(email: str, password: str, db_path: Path = DB_PATH) -> int | None:
    try:
        email = normalize_email(email)
    except ValueError:
        return None
    lookup = """
        SELECT u.id, u.password_hash, s.failed_logins, s.locked_until, s.inactive
        FROM users AS u JOIN contact_details AS c ON c.user_id=u.id
        LEFT JOIN account_security AS s ON s.user_id=u.id WHERE c.email=?
    """
    with database(db_path) as conn:
        snapshot = conn.execute(lookup,(email,)).fetchone()
    # Run the expensive check outside SQLite's global writer lock.
    candidate_hash = snapshot["password_hash"] if snapshot else DUMMY_HASH
    matched = _password_matches(password,candidate_hash)
    if snapshot is None:
        return None
    with database(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        now = int(time())
        user = conn.execute(lookup,(email,)).fetchone()
        if (user is None or user["inactive"] or (user["locked_until"] or 0) > now
            or user["id"] != snapshot["id"] or user["password_hash"] != candidate_hash):
            return None
        if matched:
            conn.execute("UPDATE account_security SET failed_logins=0,locked_until=0 WHERE user_id=?",(user["id"],))
            return user["id"]
        failures = (0 if user["locked_until"] else (user["failed_logins"] or 0)) + 1
        conn.execute(
            """INSERT INTO account_security (user_id,failed_logins,locked_until) VALUES (?,?,?)
               ON CONFLICT(user_id) DO UPDATE SET failed_logins=excluded.failed_logins,locked_until=excluded.locked_until""",
            (user["id"],failures,now+300 if failures >= 5 else 0),
        )
    return None


def account_role(user_id: int, db_path: Path = DB_PATH) -> str | None:
    with database(db_path) as conn:
        row = conn.execute(
            """SELECT u.account_role FROM users u LEFT JOIN account_security s ON s.user_id=u.id
               WHERE u.id=? AND coalesce(s.inactive,0)=0""", (user_id,)
        ).fetchone()
    return row["account_role"] if row else None


def delete_commuter(user_id: int, password: str, db_path: Path = DB_PATH) -> bool:
    """Recheck the password before deleting the account and its linked rows."""
    with database(db_path) as conn:
        row = conn.execute(
            "SELECT password_hash FROM users WHERE id = ? AND account_role = 'commuter'",
            (user_id,),
        ).fetchone()
        if not row or not _password_matches(password, row["password_hash"]):
            return False
        result = conn.execute(
            "DELETE FROM users WHERE id = ? AND account_role = 'commuter' AND password_hash = ?",
            (user_id, row["password_hash"]),
        )
        return result.rowcount == 1


def _main() -> None:
    parser = argparse.ArgumentParser(description="Provision a transport dashboard admin.")
    parser.add_argument("command", choices=["create-admin"])
    parser.add_argument("college_email")
    args = parser.parse_args()
    print("Admin sign-in stores your college email, password hash and consent timestamp.")
    if input("Consent to create this admin account? [y/N] ").strip().lower() not in {"y", "yes"}:
        parser.exit(1, "Admin account creation cancelled.\n")
    password = getpass("Admin password (10 or more characters): ")
    if password != getpass("Confirm admin password: "):
        parser.error("The passwords do not match.")
    try:
        initialize_database()
        create_admin(args.college_email, password, True)
    except ValueError as error:
        parser.error(str(error))
    print("Admin account created. Sign in to open the transport dashboard.")


if __name__ == "__main__":
    _main()
