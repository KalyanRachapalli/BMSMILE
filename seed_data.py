"""Build a fresh SQLite demo with synthetic commuters and reproducible demand."""

import argparse
import os
from dataclasses import dataclass, field
from pathlib import Path
from random import Random
from secrets import token_urlsafe
from tempfile import TemporaryDirectory

import bcrypt

import config
from core.auth import create_admin, normalize_email, register_commuter
from core.db import database, initialize_database
from core.impact import current_month, estimate_impact, save_monthly_impact
from core.profiles import CommuteProfile, save_profile
from core.zones import CommuteNetwork

DEFAULT_SEED = 2026
DEFAULT_DEMO_DB = config.DATA_DIR / "demo.db"
ADMIN_LOCAL_PART = "transport.demo"
DRIVER_LOCAL_PART = "driver.demo"
RIDER_LOCAL_PART = "rider.demo"
ARRIVAL_BINS = (480, 510, 540)
# Counts for 08:00, 08:30 and 09:00. Small cells exercise suppression.
# The two named commuters are added separately.
COMMUTERS_BY_ZONE = {
    "yelahanka_new_town": (5, 11, 6),
    "yelahanka_old_town": (4, 9, 5),
    "jakkur": (4, 10, 4),
    "vidyaranyapura": (4, 8, 3),
    "hebbal": (4, 12, 4),
    "sahakar_nagar": (3, 6, 3),
    "thanisandra": (3, 6, 3),
    "kogilu": (3, 6, 4),
    "doddaballapur_road": (3, 6, 3),
    "devanahalli": (2, 4, 2),
    "hennur": (2, 5, 3),
    "rajanukunte": (2, 5, 2),
    "kodigehalli": (3, 4, 2),
}


@dataclass(frozen=True)
class SeedSummary:
    commuters: int
    reports: int
    month: str
    demo_password: str = field(repr=False, compare=False)


def demo_email(local_part: str) -> str:
    return normalize_email(f"{local_part}@{config.COLLEGE_EMAIL_DOMAIN.strip()}")


def _make_profile(
    rng: Random, network: CommuteNetwork, number: int, zone: str, arrival_bin: int
) -> CommuteProfile:
    modes = {"car": 27, "bike": 22, "bus": 38}
    if network.transit_corridor("metro", zone):
        modes["metro"] = 13
    if network.distance_km(zone) <= config.ACTIVE_TRAVEL_MAX_KM:
        modes.update(walk=23, cycle=17)

    mode = rng.choices(list(modes), weights=list(modes.values()))[0]
    arrival = arrival_bin + rng.randrange(0, 30, 5)
    departure = rng.randrange(930, 1030, 5)
    vehicle = mode if mode in {"car", "bike"} else None
    fuel = None
    mileage = None
    if mode == "car":
        fuel = rng.choices(["petrol", "diesel"], weights=[82, 18])[0]
        mileage = float(rng.randint(12, 19))
    elif mode == "bike":
        fuel = "petrol"
        mileage = float(rng.randint(37, 53))

    return CommuteProfile(
        alias=f"Commuter {number:03d}",
        campus_role=rng.choices(["student", "staff"], weights=[76, 24])[0],
        zone_id=zone,
        arrival_start=arrival,
        arrival_end=arrival + rng.choice([25, 30, 35, 40]),
        departure_start=departure,
        departure_end=departure + rng.choice([20, 30, 40]),
        current_mode=mode,
        vehicle_type=vehicle,
        fuel_type=fuel,
        mileage_km_per_litre=mileage,
        seats_offered=rng.randint(1, 3) if mode == "car" and rng.random() < 0.55 else 0,
        seats_needed=int(mode in {"bus", "metro", "bike"} and rng.random() < 0.35),
        willing_to_switch=rng.random() < 0.65,
    )


def _populate(db_path: Path, seed: int, month: str, demo_password: str) -> SeedSummary:
    network = CommuteNetwork.from_config(*initialize_database(db_path))
    rng = Random(seed)
    create_admin(demo_email(ADMIN_LOCAL_PART), demo_password, True, db_path)
    driver_id = register_commuter(demo_email(DRIVER_LOCAL_PART), demo_password, True, db_path, phone="+919000000001")
    rider_id = register_commuter(demo_email(RIDER_LOCAL_PART), demo_password, True, db_path, phone="+919000000002")
    save_profile(driver_id, CommuteProfile(
        "Demo Driver", "staff", "hebbal", 510, 540, 960, 990, "car",
        vehicle_type="car", fuel_type="petrol", mileage_km_per_litre=15, seats_offered=2,
    ), db_path)
    save_profile(rider_id, CommuteProfile(
        "Demo Rider", "student", "jakkur", 525, 555, 960, 990, "bus", seats_needed=1,
    ), db_path)

    profiles = []
    for zone, bin_counts in COMMUTERS_BY_ZONE.items():
        for arrival_bin, count in zip(ARRIVAL_BINS, bin_counts):
            for _ in range(count):
                profiles.append(_make_profile(rng, network, len(profiles) + 1, zone, arrival_bin))

    # Population-only accounts have an undisclosed random password. Only the
    # three named accounts above can sign in with the shared demo credential.
    population_hash = bcrypt.hashpw(token_urlsafe(32).encode(), bcrypt.gensalt())
    population_ids = []
    with database(db_path) as conn:
        conn.execute("INSERT INTO app_metadata VALUES ('dataset','synthetic')")
        for number in range(1, len(profiles) + 1):
            user_id = conn.execute(
                "INSERT INTO users (password_hash, privacy_consented_at) VALUES (?, CURRENT_TIMESTAMP)",
                (population_hash,),
            ).lastrowid
            conn.execute(
                "INSERT INTO contact_details (user_id, email) VALUES (?, ?)",
                (user_id, demo_email(f"commuter{number:03d}.demo")),
            )
            population_ids.append(user_id)

    reports = 0
    for user_id, profile in zip(population_ids, profiles):
        save_profile(user_id, profile, db_path)
        if rng.random() >= 0.36:
            continue
        mode = profile.current_mode
        if mode in {"car", "bike"}:
            mode = "carpool" if profile.seats_offered else "bus"
        estimate = estimate_impact(
            network.distance_km(profile.zone_id),
            profile.mileage_km_per_litre or config.DEFAULT_BASELINE_MILEAGE_KM_PER_LITRE,
            profile.fuel_type or config.DEFAULT_BASELINE_FUEL,
            mode,
        )
        save_monthly_impact(user_id, month, estimate, db_path)
        reports += 1
    return SeedSummary(len(profiles) + 2, reports, month, demo_password)


def seed_database(db_path: Path, *, seed: int = DEFAULT_SEED, month: str | None = None) -> SeedSummary:
    """Publish a fully generated sample database at a new path."""
    month = current_month() if month is None else month
    year, separator, month_number = month.partition("-")
    if len(year) != 4 or not year.isascii() or not year.isdecimal() or separator != "-" or month_number not in {
        f"{number:02d}" for number in range(1, 13)
    }:
        raise ValueError("Use a report month in YYYY-MM format.")

    if db_path.exists():
        raise FileExistsError(f"{db_path} already exists. Choose a new path with --db.")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    demo_password = token_urlsafe(24)
    # Stage beside the destination. The final link publishes a complete
    # database in one operation, and fails if another process claimed the path.
    with TemporaryDirectory(prefix=".mobility-seed-", dir=db_path.parent) as folder:
        staged = Path(folder) / "seed.db"
        summary = _populate(staged, seed, month, demo_password)
        try:
            os.link(staged, db_path)
        except FileExistsError as error:
            raise FileExistsError(f"{db_path} already exists. Choose a new path with --db.") from error
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DEMO_DB, help="new database path (default: data/demo.db)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="random seed (default: 2026)")
    parser.add_argument("--month", help="report month in YYYY-MM form (default: current Bengaluru month)")
    args = parser.parse_args()
    try:
        summary = seed_database(args.db, seed=args.seed, month=args.month)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Created {args.db} with {summary.commuters} synthetic commuters and one admin.")
    print(f"Generated {summary.reports} synthetic impact reports for {summary.month}.")
    print("The three named demo accounts share this one-time password; store it privately:")
    print(summary.demo_password)


if __name__ == "__main__":
    main()
