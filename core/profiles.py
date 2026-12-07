"""Commute profile validation and storage."""

import math
import sqlite3
from contextlib import nullcontext
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from config import DB_PATH
from core.db import database

CAMPUS_ROLES = {"student": "Student", "staff": "Staff"}
TRAVEL_MODES = {
    "car": "Car", "bike": "Motorbike", "bus": "Bus",
    "metro": "Metro", "walk": "Walk", "cycle": "Cycle",
}
VEHICLES = {None: "No vehicle", "car": "Car", "bike": "Motorbike"}
FUELS = {None: "Choose a fuel", "petrol": "Petrol", "diesel": "Diesel"}
MAX_SEATS = 8


@dataclass(frozen=True)
class CommuteProfile:
    alias: str
    campus_role: str
    zone_id: str
    arrival_start: int
    arrival_end: int
    departure_start: int
    departure_end: int
    current_mode: str
    vehicle_type: str | None = None
    fuel_type: str | None = None
    mileage_km_per_litre: float | None = None
    seats_offered: int = 0
    seats_needed: int = 0
    willing_to_switch: bool = False


def get_profile(user_id: int, db_path: Path = DB_PATH) -> CommuteProfile | None:
    with database(db_path) as conn:
        return read_profile(conn, user_id)


def read_profile(conn: sqlite3.Connection, user_id: int) -> CommuteProfile | None:
    row = conn.execute(
        """
        SELECT p.* FROM profiles AS p
        JOIN users AS u ON u.id = p.user_id AND u.account_role = 'commuter'
        WHERE p.user_id = ?
        """,
        (user_id,),
    ).fetchone()
    return profile_from_row(row) if row is not None else None


def profile_from_row(row: sqlite3.Row) -> CommuteProfile:
    values = {field.name: row[field.name] for field in fields(CommuteProfile)}
    values["willing_to_switch"] = bool(values["willing_to_switch"])
    return CommuteProfile(**values)


def save_profile(user_id: int, profile: CommuteProfile, db_path: Path = DB_PATH, *,
                 connection: sqlite3.Connection | None = None) -> None:
    alias = profile.alias.strip()
    if (
        not 1 <= len(alias) <= 40
        or not alias[0].isalpha()
        or not all(char.isalnum() or char in " _-" for char in alias)
    ):
        raise ValueError("Use a nickname that starts with a letter and uses letters, digits, spaces, hyphens or underscores.")
    if profile.campus_role not in CAMPUS_ROLES or profile.current_mode not in TRAVEL_MODES:
        raise ValueError("Choose a valid campus role and travel mode.")
    for label, start, end in (
        ("Arrival", profile.arrival_start, profile.arrival_end),
        ("Departure", profile.departure_start, profile.departure_end),
    ):
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= 1440:
            raise ValueError(f"{label} must start before it ends within the same day.")
    if profile.vehicle_type not in VEHICLES or profile.fuel_type not in FUELS:
        raise ValueError("Choose a valid vehicle type and fuel.")
    if any(
        type(seats) is not int or not 0 <= seats <= MAX_SEATS
        for seats in (profile.seats_offered, profile.seats_needed)
    ):
        raise ValueError(f"Choose a whole number between 0 and {MAX_SEATS} for each seat count.")
    if profile.seats_offered and (profile.seats_needed or profile.vehicle_type != "car"):
        raise ValueError("You can offer seats if a car is available and you do not need a seat.")

    values = asdict(profile)
    values.update(user_id=user_id, alias=alias)
    if profile.vehicle_type is None:
        values.update(fuel_type=None, mileage_km_per_litre=None)
    else:
        mileage = profile.mileage_km_per_litre
        if not profile.fuel_type or mileage is None or not math.isfinite(mileage) or mileage <= 0:
            raise ValueError("Choose a fuel and enter positive mileage for your vehicle.")

    with (database(db_path) if connection is None else nullcontext(connection)) as conn:
        user = conn.execute(
            "SELECT id FROM users WHERE id = ? AND account_role = 'commuter'", (user_id,)
        ).fetchone()
        if user is None:
            raise ValueError("Sign in as a commuter to save your profile.")
        if not conn.execute("SELECT 1 FROM zones WHERE id = ?", (profile.zone_id,)).fetchone():
            raise ValueError("Choose a residential zone from the list.")
        conn.execute(
            """
            INSERT INTO profiles (
                user_id, alias, campus_role, zone_id, arrival_start, arrival_end,
                departure_start, departure_end, current_mode, vehicle_type, fuel_type,
                mileage_km_per_litre, seats_offered, seats_needed, willing_to_switch
            ) VALUES (
                :user_id, :alias, :campus_role, :zone_id, :arrival_start, :arrival_end,
                :departure_start, :departure_end, :current_mode, :vehicle_type, :fuel_type,
                :mileage_km_per_litre, :seats_offered, :seats_needed, :willing_to_switch
            )
            ON CONFLICT (user_id) DO UPDATE SET
                alias = excluded.alias, campus_role = excluded.campus_role, zone_id = excluded.zone_id,
                arrival_start = excluded.arrival_start, arrival_end = excluded.arrival_end,
                departure_start = excluded.departure_start, departure_end = excluded.departure_end,
                current_mode = excluded.current_mode, vehicle_type = excluded.vehicle_type,
                fuel_type = excluded.fuel_type, mileage_km_per_litre = excluded.mileage_km_per_litre,
                seats_offered = excluded.seats_offered, seats_needed = excluded.seats_needed,
                willing_to_switch = excluded.willing_to_switch
            """,
            values,
        )
