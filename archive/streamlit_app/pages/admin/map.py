"""Map public commute geometry and privacy-filtered zone counts."""

import folium
from folium.plugins import HeatMap

from core.zones import CommuteNetwork

CORRIDOR_COLORS = ("#185FA5", "#3B6D11", "#994A18", "#6A438E")


def build_commute_map(network: CommuteNetwork, visible_zone_counts: dict[str, int], *, approximate=False) -> folium.Map:
    campus = (network.campus["lat"], network.campus["lon"])
    commute_map = folium.Map(location=campus, zoom_start=11, tiles="OpenStreetMap", control_scale=True)
    routes = folium.FeatureGroup(name="Corridors").add_to(commute_map)
    zones = folium.FeatureGroup(name="Residential zones").add_to(commute_map)
    for index, corridor in enumerate(network.corridors):
        points = [(network.zones[zone_id]["lat"], network.zones[zone_id]["lon"]) for zone_id in corridor["zone_ids"]]
        folium.PolyLine(
            [*points, campus], tooltip=f"{corridor['name']} corridor (illustrative)",
            color=CORRIDOR_COLORS[index % len(CORRIDOR_COLORS)], weight=3, dash_array="8 6",
        ).add_to(routes)

    heat_points = []
    for zone_id, zone in network.zones.items():
        point = (zone["lat"], zone["lon"])
        count = visible_zone_counts.get(zone_id)
        label = zone["name"]
        if count is not None:
            prefix = "approx. " if approximate else ""
            label += f" · {prefix}{count} visible commuters"
            heat_points.append([*point, count])
        folium.CircleMarker(
            point, radius=5, tooltip=label, color="#164C63",
            fill=True, fill_color="#F1FAFC", fill_opacity=1,
        ).add_to(zones)
    if heat_points:
        density = folium.FeatureGroup(name="Visible commuter density").add_to(commute_map)
        HeatMap(
            heat_points, control=False, radius=28, blur=18, min_opacity=0.15,
            max_zoom=11, max=max(point[2] for point in heat_points),
        ).add_to(density)
    folium.Marker(
        campus, tooltip="BMSIT&M campus gate (approximate)",
        icon=folium.Icon(color="red", icon="flag"),
    ).add_to(commute_map)
    folium.LayerControl(collapsed=False).add_to(commute_map)
    return commute_map
