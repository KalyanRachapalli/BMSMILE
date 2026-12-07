"""Load role-gated dashboard figures from privacy-filtered cells."""

from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path

import config
from core.db import database
from core.impact import current_month
from core.privacy import ImpactSummary, ZoneTimeCount, read_monthly_impact, read_publishable_cells
from core.security import require_admin
from core.trips import today
from core.zones import CommuteNetwork


@dataclass(frozen=True)
class ShuttleRecommendation:
    corridor_id: str
    window_start: int
    commuters: int


@dataclass(frozen=True)
class DashboardData:
    cells: tuple[ZoneTimeCount, ...]
    zone_counts: dict[str, int]
    corridor_counts: dict[str, int]
    arrival_counts: dict[int, int]
    shuttles: tuple[ShuttleRecommendation, ...]
    impact: ImpactSummary
    month: str
    window_minutes: int
    k: int
    shuttle_threshold: int


def load_dashboard(
    admin_id: int, network: CommuteNetwork, db_path: Path = config.DB_PATH, *, month: str | None = None
) -> DashboardData:
    """Return only the aggregates needed by the transport dashboard."""
    k = config.ANONYMITY_K
    window_minutes = config.ADMIN_ARRIVAL_WINDOW_MINUTES
    threshold = config.SHUTTLE_THRESHOLD
    if type(k) is not int or k < 3:
        raise ValueError("Admin privacy requires at least three commuters per published group.")
    if type(window_minutes) is not int or not 1 <= window_minutes <= 1440:
        raise ValueError("Admin arrival bins must be between 1 and 1440 minutes.")
    if type(threshold) is not int or threshold < 0:
        raise ValueError("Shuttle demand threshold must be a non-negative whole number.")

    month = current_month() if month is None else month
    with database(db_path) as conn:
        # Authorization and both aggregate queries use the same database snapshot.
        conn.execute("BEGIN")
        admin = conn.execute(
            """SELECT 1 FROM users u LEFT JOIN account_security s ON s.user_id=u.id
               WHERE u.id=? AND u.account_role='admin' AND coalesce(s.inactive,0)=0
               AND coalesce(s.restriction_until,0)<=CAST(strftime('%s','now') AS INTEGER)""", (admin_id,)
        ).fetchone()
        if admin is None:
            raise PermissionError("Transport dashboard access requires an admin account.")
        cells = read_publishable_cells(conn, k, window_minutes)
        impact = read_monthly_impact(conn, month, sum(cell.commuters for cell in cells), k, window_minutes)

    zone_counts: Counter[str] = Counter()
    arrival_counts: Counter[int] = Counter()
    for cell in cells:
        zone_counts[cell.zone_id] += cell.commuters
        arrival_counts[cell.window_start] += cell.commuters

    shuttles = []
    corridor_counts = {}
    for corridor in network.corridors:
        corridor_id = corridor["id"]
        corridor_windows: Counter[int] = Counter()
        for cell in cells:
            if cell.zone_id in corridor["zone_ids"]:
                corridor_windows[cell.window_start] += cell.commuters
        if corridor_windows:
            corridor_counts[corridor_id] = sum(corridor_windows.values())
        for window_start, commuters in corridor_windows.items():
            if commuters > threshold:
                shuttles.append(ShuttleRecommendation(corridor_id, window_start, commuters))
    shuttles.sort(key=lambda shuttle: (-shuttle.commuters, shuttle.window_start, shuttle.corridor_id))

    return DashboardData(
        cells, dict(zone_counts), corridor_counts, dict(arrival_counts), tuple(shuttles),
        impact, month, window_minutes, k, threshold,
    )


def published_dashboard(data: DashboardData) -> DashboardData:
    """Strip raw cells and round counts after evaluating operational thresholds."""
    return replace(
        data, cells=(),
        zone_counts={key: round_count(count) for key, count in data.zone_counts.items()},
        corridor_counts={key: round_count(count) for key, count in data.corridor_counts.items()},
        arrival_counts={key: round_count(count) for key, count in data.arrival_counts.items()},
        shuttles=tuple(replace(shuttle, commuters=round_count(shuttle.commuters)) for shuttle in data.shuttles),
        impact=replace(data.impact, adoption_rate=None),
    )


def round_count(count):
    increment = config.ADMIN_COUNT_INCREMENT
    if type(increment) is not int or increment < 1:
        raise ValueError("The publication increment must be a positive integer.")
    return ((2 * count + increment) // (2 * increment)) * increment


def mobility_signals(admin_id, db_path=config.DB_PATH):
    """Publish aggregate-only trip and wait-list cohorts."""
    with database(db_path) as conn:
        conn.execute("BEGIN")
        require_admin(conn,admin_id)
        waitlist = conn.execute("""
            SELECT z.name,i.direction,(i.start_min / :window) * :window AS bin,count(*) AS total
            FROM commute_interest i JOIN zones z ON z.id=i.zone_id
            JOIN account_security s ON s.user_id=i.user_id AND s.inactive=0
            WHERE s.restriction_until<=CAST(strftime('%s','now') AS INTEGER)
            GROUP BY i.zone_id,i.direction,bin HAVING count(*) >= :k
            ORDER BY z.name,i.direction,bin
        """,{"window":config.ADMIN_ARRIVAL_WINDOW_MINUTES,"k":config.ANONYMITY_K}).fetchall()
        totals = conn.execute("""
            WITH scoped AS (
                SELECT p.zone_id,(p.arrival_start / :window) * :window AS bin,
                       count(DISTINCT t.driver_id) AS drivers,count(DISTINCT t.id) AS trips
                FROM trips t JOIN profiles p ON p.user_id=t.driver_id
                JOIN account_security s ON s.user_id=t.driver_id AND s.inactive=0
                WHERE t.status='open' AND t.day>=:day AND t.reconfirm=0
                AND s.restriction_until<=CAST(strftime('%s','now') AS INTEGER)
                GROUP BY p.zone_id,bin HAVING count(DISTINCT t.driver_id)>=:k
            ) SELECT SUM(trips) FROM scoped
        """,{"window":config.ADMIN_ARRIVAL_WINDOW_MINUTES,"k":config.ANONYMITY_K,
              "day":today().isoformat()}).fetchone()[0]
        return [(row[0],row[1],row[2],round_count(row["total"])) for row in waitlist], (
            round_count(totals) if totals is not None else None
        )


def pilot_corridors(admin_id, db_path=config.DB_PATH):
    with database(db_path) as conn:
        require_admin(conn,admin_id)
        return conn.execute("""SELECT c.id,c.name,coalesce(p.active,0) AS active FROM corridors c
                               LEFT JOIN corridor_pilots p ON p.corridor_id=c.id ORDER BY c.name""").fetchall()


def set_pilot(admin_id, corridor_id, active, db_path=config.DB_PATH):
    with database(db_path) as conn:
        require_admin(conn,admin_id)
        if not conn.execute("SELECT 1 FROM corridors WHERE id=?",(corridor_id,)).fetchone():
            raise ValueError("Choose an existing corridor.")
        conn.execute("""INSERT INTO corridor_pilots (corridor_id,active) VALUES (?,?)
                        ON CONFLICT(corridor_id) DO UPDATE SET active=excluded.active,updated_at=CURRENT_TIMESTAMP""",
                     (corridor_id,int(bool(active))))
