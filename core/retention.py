"""Preview or purge expired codes and old read notifications on a working database."""

import argparse
from core.clock import epoch as time

from core.db import database, initialize_database

RULES = {
    "verification_codes": "issued_at<=?",
    "verification_issuance": "issued_at<=?",
    "boarding_codes": "expires_at<=?",
    "notifications": "read_at IS NOT NULL AND CAST(strftime('%s',read_at) AS INTEGER)<=?",
}


def clean(*, apply=False, read_notification_days=90, db_path=None):
    if not 1 <= read_notification_days <= 3650:
        raise ValueError("Choose a notification retention period of 1 through 3650 days.")
    now = int(time())
    cutoffs = (now-900,now-3600,now,now-read_notification_days*86400)
    # Use the normal guard against changing the original database.
    if apply:
        initialize_database(db_path) if db_path is not None else initialize_database()
    with (database(db_path) if db_path is not None else database()) as conn:
        conn.execute("BEGIN IMMEDIATE" if apply else "BEGIN")
        result = {}
        for (table,predicate),cutoff in zip(RULES.items(),cutoffs):
            if apply:
                result[table] = conn.execute(f"DELETE FROM {table} WHERE {predicate}",(cutoff,)).rowcount
            else:
                result[table] = conn.execute(f"SELECT count(*) FROM {table} WHERE {predicate}",(cutoff,)).fetchone()[0]
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--read-notification-days",type=int,default=90)
    parser.add_argument("--apply",action="store_true",help="Purge the previewed classes of records.")
    args = parser.parse_args()
    for table,count in clean(apply=args.apply,read_notification_days=args.read_notification_days).items():
        print(f"{table}: {count}")


if __name__ == "__main__":
    main()

