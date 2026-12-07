"""Durable, bounded delivery of optional ride emails outside request handlers."""

import logging
from core.clock import epoch as time

from core import security
from core.db import database

LOG = logging.getLogger(__name__)
EVENTS = {"accept","decline","driver-cancel","driver-seat-cancel","driver-edit","cancel","no-show","reminder"}


def enqueue(conn, user_id, notification_id, event):
    if event.partition(":")[0] not in EVENTS or not security.smtp_configured() or security.is_synthetic(conn):
        return
    conn.execute("""
        INSERT INTO notification_email_outbox(notification_id)
        SELECT ? WHERE coalesce((SELECT email_notifications FROM notification_preferences WHERE user_id=?),1)=1
    """, (notification_id, user_id))


def _claim(path):
    now = int(time())
    with database(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        if security.is_synthetic(conn):
            return None
        row = conn.execute("""
            SELECT o.notification_id,o.attempts,n.message,c.email,
                   coalesce(p.email_notifications,1) AND coalesce(s.inactive,0)=0
                       AND s.email_verified_at IS NOT NULL AS deliver
            FROM notification_email_outbox o
            JOIN notifications n ON n.id=o.notification_id
            JOIN contact_details c ON c.user_id=n.user_id
            LEFT JOIN account_security s ON s.user_id=n.user_id
            LEFT JOIN notification_preferences p ON p.user_id=n.user_id
            WHERE o.status='pending' AND o.retry_at<=? AND o.lease_until<=?
            ORDER BY o.notification_id LIMIT 1
        """, (now,now)).fetchone()
        if row:
            conn.execute("UPDATE notification_email_outbox SET lease_until=? WHERE notification_id=?",
                         (now+120,row["notification_id"]))
        return row


def deliver_due(path, *, limit=10):
    if not security.smtp_configured():
        return
    for _ in range(limit):
        row = _claim(path)
        if row is None:
            return
        status, retry_at = "skipped", 0
        attempts = row["attempts"]
        if row["deliver"]:
            attempts += 1
            try:
                security.deliver_email(row["email"],"BMSMiles ride update",row["message"])
                status = "sent"
            except (OSError, ValueError, KeyError) as error:
                LOG.warning("BMSMiles ride email delivery failed (%s, attempt %s).", type(error).__name__, attempts)
                status = "failed" if attempts >= 3 else "pending"
                retry_at = int(time()) + 60 * 2**attempts
        with database(path) as conn:
            conn.execute("""
                UPDATE notification_email_outbox SET status=?,attempts=?,retry_at=?,lease_until=0
                WHERE notification_id=?
            """, (status,attempts,retry_at,row["notification_id"]))
