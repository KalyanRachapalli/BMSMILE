"""Load and validate the static campus commute network."""

import json
import math
from dataclasses import dataclass
from pathlib import Path

from config import CORRIDORS_PATH, EARTH_RADIUS_KM, ROAD_FACTOR, ZONES_PATH


@dataclass(frozen=True)
class CommuteNetwork:
    campus: dict
    zones: dict[str, dict]
    corridors: list[dict]

    @classmethod
    def from_config(cls, zone_config: dict, corridor_config: dict) -> "CommuteNetwork":
        return cls(
            campus=zone_config["campus"],
            zones={zone["id"]: zone for zone in zone_config["zones"]},
            corridors=corridor_config["corridors"],
        )

    def distance_km(self, zone_id: str) -> float:
        """Estimate one-way road distance using public centroids."""
        zone = self.zones[zone_id]
        return ROAD_FACTOR * haversine_km(zone["lat"], zone["lon"], self.campus["lat"], self.campus["lon"])

    def transit_corridor(self, mode: str, *zone_ids: str) -> dict | None:
        flag = {"bus": "bmtc_bus_placeholder", "metro": "metro_feeder_placeholder"}[mode]
        return next(
            (corridor for corridor in self.corridors
             if corridor[flag] and all(zone_id in corridor["zone_ids"] for zone_id in zone_ids)),
            None,
        )


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between latitude/longitude pairs in degrees."""
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    term = math.sin(d_lat / 2) ** 2 + (
        math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(min(1.0, term)))


def load_network(
    zones_path: Path = ZONES_PATH, corridors_path: Path = CORRIDORS_PATH
) -> tuple[dict, dict]:
    """Return the zone and corridor documents with checked references."""
    try:
        zone_data = zones_path.read_text(encoding="utf-8")
        corridor_data = corridors_path.read_text(encoding="utf-8")
        zone_config = json.loads(zone_data)
        corridor_config = json.loads(corridor_data)
        zones = zone_config["zones"]
        corridors = corridor_config["corridors"]

        zones_by_id = {zone["id"]: zone for zone in zones}
        if not zones or len(zones_by_id) != len(zones):
            raise ValueError("Zone IDs must be unique and the list must be nonempty.")
        for point in [zone_config["campus"], *zones]:
            if not (-90 <= point["lat"] <= 90 and -180 <= point["lon"] <= 180):
                raise ValueError(f"Coordinates are out of range for {point['name']}.")

        for zone in zones:
            for neighbor_id in zone["adjacent"]:
                if neighbor_id == zone["id"] or neighbor_id not in zones_by_id:
                    raise ValueError(f"Invalid neighbor {neighbor_id!r} for {zone['id']}.")
                if zone["id"] not in zones_by_id[neighbor_id]["adjacent"]:
                    raise ValueError(f"Adjacency must work both ways for {zone['id']} and {neighbor_id}.")
            if len(set(zone["adjacent"])) != len(zone["adjacent"]):
                raise ValueError(f"Duplicate neighbors for {zone['id']}.")

        if not corridors or len({corridor["id"] for corridor in corridors}) != len(corridors):
            raise ValueError("Corridor IDs must be unique and the list must be nonempty.")
        covered_zones = set()
        for corridor in corridors:
            path = corridor["zone_ids"]
            if not path or len(set(path)) != len(path) or not set(path) <= zones_by_id.keys():
                raise ValueError(f"Corridor {corridor['id']} has an empty path, duplicate or unknown zone.")
            covered_zones.update(path)
        if covered_zones != zones_by_id.keys():
            raise ValueError("Every residential zone must belong to at least one corridor.")
    except (KeyError, TypeError) as error:
        raise ValueError(f"Invalid zone or corridor configuration: {error}") from error

    return zone_config, corridor_config
