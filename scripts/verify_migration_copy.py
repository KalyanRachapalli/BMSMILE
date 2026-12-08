"""Upgrade a temporary SQLite backup and compare its core row counts."""

import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import ORIGINAL_DB_PATH
from core.db import database, initialize_database
from core.migrations import copy_database


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ORIGINAL_DB_PATH,
                        help="SQLite database to back up and test (default: original mobility.db)")
    source = parser.parse_args().source.resolve()
    if not source.is_file():
        raise SystemExit(f"Source database not found: {source}")
    with TemporaryDirectory(prefix="bmsmiles-migration-copy-") as directory:
        copy = Path(directory) / "mobility-copy.db"
        copy_database(source, copy)
        with database(copy) as conn:
            available_tables = {row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
            print(f"source_tables={sorted(available_tables)}")
            before = {
                table: conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("users", "profiles", "match_requests", "trips", "bookings")
                if table in available_tables
            }
            version_before = (conn.execute("SELECT max(version) FROM schema_version").fetchone()[0]
                              if "schema_version" in available_tables else 0)

        initialize_database(copy)
        with database(copy) as conn:
            after = {
                table: conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in before
            }
            version_after = conn.execute("SELECT max(version) FROM schema_version").fetchone()[0]
            foreign_keys = conn.execute("PRAGMA foreign_key_check").fetchall()
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]

        print(f"source_version={version_before} upgraded_version={version_after}")
        print(f"rows_before={before}")
        print(f"rows_after={after}")
        print(f"row_counts_preserved={before == after}")
        print(f"foreign_key_violations={len(foreign_keys)} integrity={integrity}")
        if before != after or foreign_keys or integrity != "ok":
            raise SystemExit("Migration copy verification failed.")


if __name__ == "__main__":
    main()
