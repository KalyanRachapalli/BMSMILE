"""Choose a commute option and explain the reason."""

from dataclasses import dataclass

from config import ACTIVE_TRAVEL_MAX_KM
from core.matcher import RankedMatch, can_use_mode
from core.profiles import CommuteProfile
from core.zones import CommuteNetwork


@dataclass(frozen=True)
class Recommendation:
    title: str
    reason: str


def recommend(
    profile: CommuteProfile, matches: list[RankedMatch], network: CommuteNetwork
) -> Recommendation:
    carpool = next((match for match in matches if match.assessment.mode == "carpool"), None)
    if carpool is not None:
        next_step = {
            None: "Send a request to coordinate a pickup after both commuters consent.",
            "pending": "Check Match requests for a response.",
            "accepted": "Open Match requests for the shared contact details.",
        }[carpool.request_status]
        return Recommendation("Carpool", "A driver and rider have enough seats and overlapping arrival times. " + next_step)

    distance = network.distance_km(profile.zone_id)
    active_modes = [mode for mode in ("walk", "cycle") if can_use_mode(profile, mode)]
    if distance <= ACTIVE_TRAVEL_MAX_KM and active_modes:
        group = next((match for match in matches if match.assessment.mode in active_modes), None)
        if group is not None:
            title = "Walking group" if group.assessment.mode == "walk" else "Cycling group"
            reason = "A compatible group has an overlapping arrival window."
        else:
            title = {"walk": "Walk", "cycle": "Cycle"}.get(profile.current_mode, "Walk or cycle")
            reason = "A group is possible when another nearby commuter shares your arrival window."
        return Recommendation(title, f"Your zone is about {distance:.1f} km from campus. {reason}")

    labels = {"bus": "BMTC bus", "metro": "Metro feeder"}
    transit_order = ("metro", "bus") if profile.current_mode == "metro" else ("bus", "metro")
    for mode in transit_order:
        corridor = network.transit_corridor(mode, profile.zone_id)
        if can_use_mode(profile, mode) and corridor is not None:
            return Recommendation(
                f"{labels[mode]} · demo placeholder",
                f"Your zone is on the {corridor['name']} corridor. Verify actual services before travelling.",
            )

    return Recommendation(
        "Keep your current commute",
        "Your saved zone and travel preferences do not currently yield a compatible switch.",
    )
