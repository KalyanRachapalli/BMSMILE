"""Match requests and contact access after both members grant consent."""

import sqlite3
from pathlib import Path

from config import DB_PATH
from core.db import database
from core.matcher import score_match
from core.profiles import read_profile
from core.zones import CommuteNetwork, load_network


def send_request(
    sender_id: int,
    recipient_id: int,
    db_path: Path = DB_PATH,
    *,
    network: CommuteNetwork | None = None,
    verified_only: bool = False,
) -> bool:
    """Recheck eligibility and record the sender's agreement to share email."""
    if sender_id == recipient_id:
        return False
    if network is None:
        network = CommuteNetwork.from_config(*load_network())
    with database(db_path) as conn:
        # Read eligibility and write the request against one set of profiles.
        conn.execute("BEGIN IMMEDIATE")
        from core.bookings import blocked
        from core.campus import commuter
        from core.security import eligible

        try:
            commuter(conn, sender_id)
            commuter(conn, recipient_id)
        except PermissionError:
            return False
        if blocked(conn, sender_id, recipient_id) or (
            verified_only and not (eligible(conn, sender_id) and eligible(conn, recipient_id))
        ):
            return False
        sender = read_profile(conn, sender_id)
        recipient = read_profile(conn, recipient_id)
        if sender is None or recipient is None or score_match(sender, recipient, network) is None:
            return False
        result = conn.execute(
            """
            INSERT INTO match_requests (requester_id, recipient_id, requester_accepted_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT DO NOTHING
            """,
            (sender_id, recipient_id),
        )
        return result.rowcount == 1


def list_requests(user_id: int, db_path: Path = DB_PATH) -> list[sqlite3.Row]:
    """Return request status and the other member's limited profile fields."""
    with database(db_path) as conn:
        return conn.execute(
            """
            SELECT m.id, m.status, m.recipient_id = :viewer AS incoming,
                   peer.alias, z.name AS zone_name, peer.arrival_start, peer.arrival_end
            FROM match_requests AS m
            JOIN users AS viewer ON viewer.id = :viewer AND viewer.account_role = 'commuter'
            JOIN profiles AS peer ON peer.user_id = CASE WHEN m.requester_id = :viewer
                THEN m.recipient_id ELSE m.requester_id END
            JOIN zones AS z ON z.id = peer.zone_id
            WHERE m.requester_id = :viewer OR m.recipient_id = :viewer
            ORDER BY m.status = 'pending' DESC, m.id DESC
            """,
            {"viewer": user_id},
        ).fetchall()


def respond_to_request(
    user_id: int, request_id: int, accept: bool, db_path: Path = DB_PATH
) -> bool:
    """Only the recipient can respond to a pending request."""
    with database(db_path) as conn:
        result = conn.execute(
            """
            UPDATE match_requests
            SET status = CASE WHEN :accept THEN 'accepted' ELSE 'rejected' END,
                requester_accepted_at = CASE WHEN :accept THEN requester_accepted_at END,
                recipient_accepted_at = CASE WHEN :accept THEN CURRENT_TIMESTAMP END
            WHERE id = :id AND recipient_id = :viewer AND status = 'pending'
                AND requester_accepted_at IS NOT NULL
                AND EXISTS (SELECT 1 FROM users WHERE id = :viewer AND account_role = 'commuter')
                AND NOT EXISTS (
                    SELECT 1 FROM account_security s WHERE s.user_id IN (requester_id,recipient_id)
                    AND (s.inactive=1 OR s.restriction_until>CAST(strftime('%s','now') AS INTEGER))
                )
                AND NOT EXISTS (
                    SELECT 1 FROM blocks b WHERE (b.blocker_id=requester_id AND b.blocked_id=recipient_id)
                       OR (b.blocker_id=recipient_id AND b.blocked_id=requester_id)
                )
            """,
            {"id": request_id, "viewer": user_id, "accept": accept},
        )
        return result.rowcount == 1


def withdraw_consent(user_id: int, request_id: int, db_path: Path = DB_PATH) -> bool:
    """Either participant can stop future in-app access to the contact."""
    with database(db_path) as conn:
        result = conn.execute(
            """
            UPDATE match_requests
            SET status = 'rejected', requester_accepted_at = NULL, recipient_accepted_at = NULL
            WHERE id = :id AND :viewer IN (requester_id, recipient_id)
                AND status IN ('pending', 'accepted')
                AND EXISTS (SELECT 1 FROM users WHERE id = :viewer AND account_role = 'commuter')
            """,
            {"id": request_id, "viewer": user_id},
        )
        return result.rowcount == 1


def get_shared_email(user_id: int, request_id: int, db_path: Path = DB_PATH) -> str | None:
    """Reveal only the other participant's email after current mutual consent."""
    with database(db_path) as conn:
        result = conn.execute(
            """
            SELECT contact.email
            FROM match_requests AS m
            JOIN users AS viewer ON viewer.id = :viewer AND viewer.account_role = 'commuter'
            JOIN contact_details AS contact ON contact.user_id = CASE WHEN m.requester_id = :viewer
                THEN m.recipient_id ELSE m.requester_id END
            JOIN users AS peer ON peer.id = contact.user_id AND peer.account_role = 'commuter'
            WHERE m.id = :id AND :viewer IN (m.requester_id, m.recipient_id)
                AND m.status = 'accepted'
                AND m.requester_accepted_at IS NOT NULL AND m.recipient_accepted_at IS NOT NULL
                AND NOT EXISTS (
                    SELECT 1 FROM blocks b WHERE (b.blocker_id=m.requester_id AND b.blocked_id=m.recipient_id)
                       OR (b.blocker_id=m.recipient_id AND b.blocked_id=m.requester_id)
                )
                AND NOT EXISTS (
                    SELECT 1 FROM account_security s WHERE s.user_id IN (m.requester_id,m.recipient_id)
                    AND (s.inactive=1 OR s.restriction_until>CAST(strftime('%s','now') AS INTEGER))
                )
            """,
            {"id": request_id, "viewer": user_id},
        ).fetchone()
    return result["email"] if result else None
