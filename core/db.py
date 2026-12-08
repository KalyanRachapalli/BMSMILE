"""SQLite connection setup and repeatable database initialization."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from config import DATA_DIR, DB_PATH, ORIGINAL_DB_PATH
from core.zones import load_network

SCHEMA_PATH = DATA_DIR / "schema.sql"


@contextmanager
def database(db_path: Path = DB_PATH) -> Iterator[sqlite3.Connection]:
    """Commit on success, roll back on failure, and always close the connection."""
    conn = sqlite3.connect(db_path, timeout=10)
    try:
        conn.row_factory = sqlite3.Row
        # SQLite requires foreign key checks to be enabled on each connection.
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA secure_delete = ON")
        with conn:
            yield conn
    finally:
        conn.close()


def initialize_database(db_path: Path = DB_PATH, *, upgrade_original: bool = False) -> tuple[dict, dict]:
    """Create tables and sync public reference data in one transaction."""
    from core.migrations import apply

    is_original = db_path.resolve() == ORIGINAL_DB_PATH.resolve() or (
        db_path.exists() and ORIGINAL_DB_PATH.exists() and db_path.samefile(ORIGINAL_DB_PATH)
    )
    if is_original and not upgrade_original:
        raise ValueError("Use a working copy or explicitly upgrade the original with python -m core.migrations.")
    zone_config, corridor_config = load_network()
    zones = zone_config["zones"]
    corridors = corridor_config["corridors"]

    db_path.parent.mkdir(parents=True, exist_ok=True)
    with database(db_path) as conn:
        # The schema is checked-in SQL. Bind every data value separately below.
        conn.executescript("BEGIN IMMEDIATE;\n" + SCHEMA_PATH.read_text(encoding="utf-8"))
        conn.executemany(
            """
            INSERT INTO zones (id, name, lat, lon) VALUES (:id, :name, :lat, :lon)
            ON CONFLICT (id) DO UPDATE SET
                name = excluded.name, lat = excluded.lat, lon = excluded.lon
            """,
            zones,
        )
        conn.executemany(
            """
            INSERT INTO corridors (id, name, bmtc_bus_placeholder, metro_feeder_placeholder)
            VALUES (:id, :name, :bmtc_bus_placeholder, :metro_feeder_placeholder)
            ON CONFLICT (id) DO UPDATE SET name = excluded.name,
                bmtc_bus_placeholder = excluded.bmtc_bus_placeholder,
                metro_feeder_placeholder = excluded.metro_feeder_placeholder
            """,
            corridors,
        )

        # These two tables contain only links from the public configuration.
        conn.execute("DELETE FROM zone_neighbors")
        conn.execute("DELETE FROM corridor_stops")
        conn.executemany(
            "INSERT INTO zone_neighbors (zone_id, neighbor_id) VALUES (?, ?)",
            ((zone["id"], neighbor) for zone in zones for neighbor in zone["adjacent"]),
        )
        conn.executemany(
            "INSERT INTO corridor_stops (corridor_id, zone_id, stop_order) VALUES (?, ?, ?)",
            (
                (corridor["id"], zone_id, stop_order)
                for corridor in corridors
                for stop_order, zone_id in enumerate(corridor["zone_ids"], start=1)
            ),
        )

        # A referenced zone cannot be removed while a profile still uses it.
        configured_zone_ids = {zone["id"] for zone in zones}
        configured_corridor_ids = {corridor["id"] for corridor in corridors}
        conn.executemany(
            "DELETE FROM zones WHERE id = ?",
            [(row["id"],) for row in conn.execute("SELECT id FROM zones")
             if row["id"] not in configured_zone_ids],
        )
        conn.executemany(
            "DELETE FROM corridors WHERE id = ?",
            [(row["id"],) for row in conn.execute("SELECT id FROM corridors")
             if row["id"] not in configured_corridor_ids],
        )
    with database(db_path) as conn:
        apply(conn)
        campus = zone_config["campus"]
        # The configured campus hub is public reference data, so commuters can
        # publish rides without waiting for an administrator to create it.
        conn.execute(
            """INSERT OR IGNORE INTO campus_stops(name,zone_id,lat,lon,active)
               VALUES (?,NULL,?,?,1)""",
            (campus["name"], campus["lat"], campus["lon"]),
        )
        conn.execute(
            """UPDATE campus_stops SET lat=?,lon=?,active=1
               WHERE name=? AND zone_id IS NULL""",
            (campus["lat"], campus["lon"], campus["name"]),
        )
    return zone_config, corridor_config


if __name__ == "__main__":
    zone_config, corridor_config = initialize_database()
    print(f"SQLite ready at {DB_PATH}")
    print(f"{len(zone_config['zones'])} zones, {len(corridor_config['corridors'])} corridors loaded.")
