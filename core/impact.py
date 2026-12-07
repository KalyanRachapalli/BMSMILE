"""Estimate personal monthly savings against a solo vehicle and log reported use."""

import math
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import config
from core.db import database

IMPACT_MODES = {
    "carpool": "Carpool",
    "bus": "BMTC bus",
    "metro": "Metro feeder",
    "walk": "Walk",
    "cycle": "Cycle",
}


@dataclass(frozen=True)
class ImpactEstimate:
    mode: str
    monthly_km: float
    baseline_fuel_litres: float
    savings_fraction: float
    fuel_saved_litres: float
    savings_inr: float
    co2_saved_kg: float
    tree_years: float


def estimate_impact(
    one_way_km: float,
    mileage_km_per_litre: float,
    fuel: str,
    mode: str,
    group_size: int = config.DEFAULT_CARPOOL_SIZE,
) -> ImpactEstimate:
    """Model personal fuel and tailpipe CO₂ avoided over one working month."""
    if not math.isfinite(one_way_km) or one_way_km < 0:
        raise ValueError("Use a finite, non-negative distance.")
    if not math.isfinite(mileage_km_per_litre) or mileage_km_per_litre <= 0:
        raise ValueError("Use a finite, positive mileage.")
    if fuel not in config.FUEL_PRICE_INR_PER_LITRE or mode not in IMPACT_MODES:
        raise ValueError("Choose a supported baseline fuel and commute mode.")
    if mode == "carpool" and (type(group_size) is not int or group_size < 2):
        raise ValueError("A carpool needs at least two occupants including the driver.")

    monthly_km = one_way_km * config.TRIPS_PER_WORKING_DAY * config.WORKING_DAYS_PER_MONTH
    baseline_litres = monthly_km / mileage_km_per_litre
    # Each occupant is allocated an equal share of one comparable vehicle.
    # Other modes avoid all of the person's baseline private vehicle fuel.
    savings_fraction = (group_size - 1) / group_size if mode == "carpool" else 1.0
    fuel_saved_litres = baseline_litres * savings_fraction
    savings_inr = fuel_saved_litres * config.FUEL_PRICE_INR_PER_LITRE[fuel]
    co2_saved_kg = fuel_saved_litres * config.CO2_KG_PER_LITRE[fuel]
    return ImpactEstimate(
        mode, monthly_km, baseline_litres, savings_fraction,
        fuel_saved_litres, savings_inr, co2_saved_kg, co2_saved_kg / config.TREE_KG_CO2_PER_YEAR,
    )


def current_month() -> str:
    return datetime.now(ZoneInfo(config.CAMPUS_TIMEZONE)).strftime("%Y-%m")


def estimate_range(distance, mileage, fuel, mode, group_size=config.DEFAULT_CARPOOL_SIZE, detour=0.20):
    """A per-person low estimate and the existing no-detour estimate."""
    if not math.isfinite(detour) or not 0 <= detour <= 1:
        raise ValueError("The detour ratio must be between zero and one.")
    high = estimate_impact(distance, mileage, fuel, mode, group_size)
    if mode != "carpool":
        return high, high
    from dataclasses import replace

    share = max(0.0, 1 - (1 + detour) / group_size)
    litres = high.baseline_fuel_litres * share
    emissions = litres * config.CO2_KG_PER_LITRE[fuel]
    return replace(high, savings_fraction=share, fuel_saved_litres=litres,
                   savings_inr=litres * config.FUEL_PRICE_INR_PER_LITRE[fuel], co2_saved_kg=emissions,
                   tree_years=emissions / config.TREE_KG_CO2_PER_YEAR), high


def get_monthly_impact(
    user_id: int, month: str, db_path: Path = config.DB_PATH
) -> sqlite3.Row | None:
    with database(db_path) as conn:
        return conn.execute(
            """
            SELECT log.adopted_mode, log.fuel_saved_litres, log.savings_inr, log.co2_saved_kg
            FROM impact_logs AS log
            JOIN users AS u ON u.id = log.user_id AND u.account_role = 'commuter'
            WHERE log.user_id = ? AND log.month = ?
            """,
            (user_id, month),
        ).fetchone()


def save_monthly_impact(
    user_id: int, month: str, estimate: ImpactEstimate, db_path: Path = config.DB_PATH
) -> bool:
    """Store one commuter-reported estimate per calendar month."""
    with database(db_path) as conn:
        result = conn.execute(
            """
            INSERT INTO impact_logs (user_id, month, adopted_mode, fuel_saved_litres, savings_inr, co2_saved_kg)
            SELECT u.id, :month, :mode, :litres, :inr, :co2
            FROM users AS u
            JOIN profiles AS p ON p.user_id = u.id
            WHERE u.id = :user_id AND u.account_role = 'commuter'
            ON CONFLICT (user_id, month) DO UPDATE SET
                adopted_mode = excluded.adopted_mode,
                fuel_saved_litres = excluded.fuel_saved_litres,
                savings_inr = excluded.savings_inr,
                co2_saved_kg = excluded.co2_saved_kg
            """,
            {
                "user_id": user_id,
                "month": month,
                "mode": estimate.mode,
                "litres": estimate.fuel_saved_litres,
                "inr": estimate.savings_inr,
                "co2": estimate.co2_saved_kg,
            },
        )
        return result.rowcount == 1


def remove_monthly_impact(user_id: int, month: str, db_path: Path = config.DB_PATH) -> bool:
    with database(db_path) as conn:
        result = conn.execute(
            """
            DELETE FROM impact_logs WHERE user_id = ? AND month = ?
                AND EXISTS (SELECT 1 FROM users WHERE id = ? AND account_role = 'commuter')
            """,
            (user_id, month, user_id),
        )
        return result.rowcount == 1
