"""Score compatible commute profiles and rank the available peers."""

from dataclasses import dataclass
from pathlib import Path

from config import (
    ACTIVE_TRAVEL_MAX_KM,
    ADJACENT_MATCH_FRACTION,
    CORRIDOR_MATCH_FRACTION,
    DB_PATH,
    MATCH_WEIGHTS,
    MIN_ARRIVAL_OVERLAP,
)
from core.db import database
from core.profiles import TRAVEL_MODES, CommuteProfile, profile_from_row, read_profile
from core.zones import CommuteNetwork


@dataclass(frozen=True)
class MatchAssessment:
    mode: str
    score: float
    overlap_minutes: int
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class RankedMatch:
    user_id: int
    alias: str
    zone_name: str
    arrival_start: int
    arrival_end: int
    assessment: MatchAssessment
    request_status: str | None


def overlap_minutes(start_a: int, end_a: int, start_b: int, end_b: int) -> int:
    """Intersection length for two same-day time windows."""
    return max(0, min(end_a, end_b) - max(start_a, start_b))


def can_use_mode(profile: CommuteProfile, mode: str) -> bool:
    return profile.current_mode == mode or profile.willing_to_switch


def _can_carpool(driver: CommuteProfile, rider: CommuteProfile) -> bool:
    return (
        driver.vehicle_type == "car"
        and can_use_mode(driver, "car")
        and driver.seats_offered >= max(1, rider.seats_needed)
        and rider.seats_offered == 0
        and (rider.seats_needed > 0 or rider.willing_to_switch)
    )


def _group_mode(a: CommuteProfile, b: CommuteProfile, network: CommuteNetwork) -> str | None:
    if a.seats_offered or b.seats_offered:
        return None
    zones = (a.zone_id, b.zone_id)
    if all(network.distance_km(zone) <= ACTIVE_TRAVEL_MAX_KM for zone in zones):
        for mode in ("walk", "cycle"):
            if can_use_mode(a, mode) and can_use_mode(b, mode):
                return mode
    for mode in ("bus", "metro"):
        if can_use_mode(a, mode) and can_use_mode(b, mode) and network.transit_corridor(mode, *zones):
            return mode
    return None


def _zone_fit(
    from_zone: str, to_zone: str, network: CommuteNetwork, *, carpool: bool
) -> tuple[float, str] | None:
    if from_zone == to_zone:
        return 1.0, "Same residential zone"
    for corridor in network.corridors:
        path = corridor["zone_ids"]
        if from_zone in path and to_zone in path:
            if not carpool or path.index(from_zone) < path.index(to_zone):
                reason = "Campus-bound pickup on the" if carpool else "Shared"
                return CORRIDOR_MATCH_FRACTION, f"{reason} {corridor['name']} corridor"
    if to_zone in network.zones[from_zone]["adjacent"]:
        return ADJACENT_MATCH_FRACTION, "Neighbouring zones with a potential detour"
    return None


def score_match(a: CommuteProfile, b: CommuteProfile, network: CommuteNetwork) -> MatchAssessment | None:
    """Return a weighted score and explanation, or no match when a gate fails."""
    arrival = overlap_minutes(a.arrival_start, a.arrival_end, b.arrival_start, b.arrival_end)
    if arrival < MIN_ARRIVAL_OVERLAP:
        return None

    if _can_carpool(a, b):
        mode = "carpool"
        zone_fit = _zone_fit(a.zone_id, b.zone_id, network, carpool=True)
    elif _can_carpool(b, a):
        mode = "carpool"
        zone_fit = _zone_fit(b.zone_id, a.zone_id, network, carpool=True)
    else:
        mode = _group_mode(a, b, network)
        zone_fit = _zone_fit(a.zone_id, b.zone_id, network, carpool=False)
    if mode is None or zone_fit is None:
        return None

    zone_fraction, zone_reason = zone_fit
    shorter_window = min(a.arrival_end - a.arrival_start, b.arrival_end - b.arrival_start)
    open_to_switch = int(a.willing_to_switch) + int(b.willing_to_switch)
    # Half of this category is earned when capacity fits (or the group needs no seats).
    # Each person open to switching adds one quarter.
    seat_switch_fraction = 0.5 + 0.25 * open_to_switch
    contributions = (
        MATCH_WEIGHTS["zone"] * zone_fraction
        + MATCH_WEIGHTS["arrival"] * (arrival / shorter_window)
        + MATCH_WEIGHTS["role"]
        + MATCH_WEIGHTS["seats_and_switch"] * seat_switch_fraction
    )
    score = round(100 * contributions / sum(MATCH_WEIGHTS.values()), 1)
    if mode == "carpool":
        role_reason = "Driver and rider fit with enough seats"
    elif mode in {"bus", "metro"}:
        role_reason = f"Compatible {TRAVEL_MODES[mode].lower()} group on a placeholder transit corridor"
    else:
        role_reason = f"Compatible {TRAVEL_MODES[mode].lower()} group within the nearby zone limit"
    switch_reason = {
        0: "Both commuters prefer to keep their current mode",
        1: "One commuter is open to changing mode",
        2: "Both commuters are open to changing mode",
    }[open_to_switch]
    return MatchAssessment(
        mode, score, arrival, (zone_reason, f"{arrival} minutes of arrival overlap", role_reason, switch_reason)
    )


def find_matches(
    user_id: int, network: CommuteNetwork, db_path: Path = DB_PATH, *, verified_only: bool = False
) -> list[RankedMatch]:
    """Rank reachable commuters with no request, a pending request, or mutual consent."""
    with database(db_path) as conn:
        conn.execute("BEGIN")
        from core.bookings import blocked
        from core.security import eligible

        if verified_only and not eligible(conn, user_id):
            return []
        profile = read_profile(conn, user_id)
        if profile is None:
            return []
        rows = conn.execute(
            """
            SELECT peer.*, request.status AS request_status
            FROM profiles AS peer
            JOIN users AS member ON member.id = peer.user_id AND member.account_role = 'commuter'
            LEFT JOIN match_requests AS request
                ON min(request.requester_id, request.recipient_id) = min(:viewer, peer.user_id)
                AND max(request.requester_id, request.recipient_id) = max(:viewer, peer.user_id)
            WHERE peer.user_id <> :viewer
                AND peer.arrival_start <= :latest_start AND peer.arrival_end >= :earliest_end
                AND (request.status IS NULL OR request.status <> 'rejected')
            """,
            {
                "viewer": user_id,
                "latest_start": profile.arrival_end - MIN_ARRIVAL_OVERLAP,
                "earliest_end": profile.arrival_start + MIN_ARRIVAL_OVERLAP,
            },
        ).fetchall()
        rows = [row for row in rows if not blocked(conn, user_id, row["user_id"])
                and (not verified_only or eligible(conn, row["user_id"]))]

    matches = []
    for row in rows:
        assessment = score_match(profile, profile_from_row(row), network)
        if assessment is not None:
            matches.append(RankedMatch(
                row["user_id"], row["alias"], network.zones[row["zone_id"]]["name"],
                row["arrival_start"], row["arrival_end"], assessment, row["request_status"],
            ))
    return sorted(matches, key=lambda match: (
        -match.assessment.score, -match.assessment.overlap_minutes, match.alias.casefold(), match.user_id
    ))
