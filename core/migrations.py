"""Ordered SQLite migrations. Each migration and its version commit together."""

import argparse
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import config

DIRECTORY = Path(__file__).with_name("migrations")


def copy_database(source: Path, destination: Path) -> None:
    """Read a consistent SQLite snapshot and publish to a previously unused path."""
    if destination.exists():
        raise FileExistsError("Choose an unused snapshot destination.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".mobility-copy-",dir=destination.parent) as folder:
        staged = Path(folder) / "snapshot.db"
        with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as reader, closing(sqlite3.connect(staged)) as writer:
            reader.backup(writer)
            if writer.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or writer.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("The source snapshot failed database integrity checks.")
        os.link(staged, destination)


def apply(conn: sqlite3.Connection, directory: Path = DIRECTORY) -> None:
    scripts = sorted(directory.glob("[0-9][0-9][0-9]_*.sql"))
    if [int(path.name[:3]) for path in scripts] != list(range(1, len(scripts) + 1)):
        raise ValueError("Migration files must have consecutive, unique versions.")
    if conn.in_transaction:
        raise ValueError("Migrate using a connection without an open transaction.")
    rebuild = any(script.read_text(encoding="utf-8").startswith("-- rebuild-with-foreign-key-check") for script in scripts)
    foreign_keys = conn.execute("PRAGMA foreign_keys").fetchone()[0]
    if rebuild:
        # Replacing a parent table with enforcement on would cascade-delete its children.
        # Each migration still checks every foreign key before committing.
        conn.execute("PRAGMA foreign_keys=OFF")
    try:
        _apply(conn, scripts)
    finally:
        if rebuild and foreign_keys:
            conn.execute("PRAGMA foreign_keys=ON")


def _apply(conn: sqlite3.Connection, scripts: list[Path]) -> None:
    while True:
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)")
            versions = [row[0] for row in conn.execute("SELECT version FROM schema_version ORDER BY version")]
            if versions != list(range(1, len(versions) + 1)) or len(versions) > len(scripts):
                raise ValueError("Unsupported database schema version.")
            if len(versions) == len(scripts):
                conn.commit()
                return
            script = scripts[len(versions)]
            statement = ""
            for line in script.read_text(encoding="utf-8").splitlines(keepends=True):
                statement += line
                if sqlite3.complete_statement(statement):
                    conn.execute(statement)
                    statement = ""
            if statement.strip():
                raise ValueError(f"Incomplete SQL in {script.name}")
            if conn.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError(f"Foreign key violation after {script.name}")
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError(f"Integrity check failed after {script.name}")
            conn.execute("INSERT INTO schema_version (version) VALUES (?)", (len(versions) + 1,))
            conn.commit()
        except BaseException:
            conn.rollback()
            raise


def main() -> None:
    from core.db import initialize_database

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--upgrade-original", action="store_true",
                        help="Intentionally upgrade the bundled original after making a backup.")
    parser.add_argument("--snapshot-original", action="store_true", help="Copy the bundled original to the new --db path first.")
    args = parser.parse_args()
    if args.snapshot_original:
        copy_database(config.ORIGINAL_DB_PATH,args.db)
    initialize_database(args.db, upgrade_original=args.upgrade_original)
    if args.snapshot_original:
        with sqlite3.connect(args.db) as conn:
            conn.execute("INSERT OR IGNORE INTO app_metadata VALUES ('dataset','synthetic')")
    print("Database initialized and versioned successfully.")


if __name__ == "__main__":
    main()

