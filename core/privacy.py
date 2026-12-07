"""Shared privacy rules for all administrator aggregates."""

import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class ZoneTimeCount:
    zone_id: str
    window_start: int
    commuters: int


@dataclass(frozen=True)
class ImpactSummary:
    fuel_saved_litres: float | None = None
    savings_inr: float | None = None
    co2_saved_kg: float | None = None
    adoption_rate: float | None = None


# Each active commuter belongs to one cell, based on arrival window start.
# All dashboard views use these publishable cells to avoid exposing small
# counts through differences between detailed and less detailed totals.
PUBLISHABLE_CELLS = """
WITH publishable_cells AS (
    SELECT p.zone_id,
           CAST(p.arrival_start / :window_minutes AS INTEGER) * :window_minutes AS window_start,
           COUNT(*) AS commuters
    FROM profiles AS p
    JOIN users AS u ON u.id = p.user_id AND u.account_role = 'commuter'
    LEFT JOIN account_security AS s ON s.user_id = p.user_id
    WHERE coalesce(s.inactive,0)=0 AND coalesce(s.restriction_until,0)<=CAST(strftime('%s','now') AS INTEGER)
    GROUP BY p.zone_id, window_start
    HAVING COUNT(*) >= :k
)
"""


def read_publishable_cells(
    conn: sqlite3.Connection, k: int, window_minutes: int
) -> tuple[ZoneTimeCount, ...]:
    rows = conn.execute(
        PUBLISHABLE_CELLS + "SELECT zone_id, window_start, commuters FROM publishable_cells",
        {"k": k, "window_minutes": window_minutes},
    ).fetchall()
    return tuple(ZoneTimeCount(row["zone_id"], row["window_start"], row["commuters"]) for row in rows)


def read_monthly_impact(
    conn: sqlite3.Connection, month: str, visible_commuters: int, k: int, window_minutes: int
) -> ImpactSummary:
    row = conn.execute(
        PUBLISHABLE_CELLS + """
        SELECT COUNT(*) AS reporting_commuters,
               SUM(log.fuel_saved_litres) AS fuel_saved_litres,
               SUM(log.savings_inr) AS savings_inr,
               SUM(log.co2_saved_kg) AS co2_saved_kg
        FROM impact_logs AS log
        JOIN profiles AS p ON p.user_id = log.user_id
        JOIN users AS u ON u.id = p.user_id AND u.account_role = 'commuter'
        LEFT JOIN account_security AS s ON s.user_id = p.user_id
        JOIN publishable_cells AS cell ON cell.zone_id = p.zone_id AND cell.window_start =
            CAST(p.arrival_start / :window_minutes AS INTEGER) * :window_minutes
        WHERE log.month = :month AND coalesce(s.inactive,0)=0
              AND coalesce(s.restriction_until,0)<=CAST(strftime('%s','now') AS INTEGER)
        HAVING COUNT(*) >= :k
        """,
        {"k": k, "window_minutes": window_minutes, "month": month},
    ).fetchone()
    if row is None:
        return ImpactSummary()

    reporters = row["reporting_commuters"]
    # A published adoption rate and its denominator would also reveal the
    # non-reporting count. Apply the minimum to both groups.
    adoption_rate = reporters / visible_commuters if visible_commuters - reporters >= k else None
    return ImpactSummary(row["fuel_saved_litres"], row["savings_inr"], row["co2_saved_kg"], adoption_rate)
