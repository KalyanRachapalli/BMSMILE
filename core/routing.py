"""An optional provider can return reliable road estimates. The offline model gives distances only."""

from dataclasses import dataclass
from typing import Protocol

from core.zones import CommuteNetwork


@dataclass(frozen=True)
class RouteEstimate:
    distance_km: float
    minutes: int | None
    source: str


class RoutingProvider(Protocol):
    def estimate(self, network: CommuteNetwork, *, zone_id: str) -> RouteEstimate: ...


class OfflineRouting:
    def estimate(self, network, *, zone_id):
        return RouteEstimate(network.distance_km(zone_id), None, "Zone centroid estimate")

