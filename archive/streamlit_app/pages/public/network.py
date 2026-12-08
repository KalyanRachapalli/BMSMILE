"""Phase 1 preview of public zones and corridors."""

import streamlit as st


def render(zone_config: dict, corridor_config: dict) -> None:
    st.header("Zones and corridors")
    campus = zone_config["campus"]
    st.info(zone_config["coordinate_notice"])
    st.write(f"Campus hub: {campus['area']} ({campus['lat']:.3f}, {campus['lon']:.3f})")

    st.subheader("Residential zones")
    zones = zone_config["zones"]
    st.dataframe(
        [{"Zone": zone["name"], "Latitude": zone["lat"], "Longitude": zone["lon"]} for zone in zones],
        hide_index=True,
    )

    st.subheader("Commute corridors")
    st.caption(corridor_config["corridor_notice"])
    zone_names = {zone["id"]: zone["name"] for zone in zones}
    for corridor in corridor_config["corridors"]:
        path = [zone_names[zone_id] for zone_id in corridor["zone_ids"]]
        st.markdown(f"**{corridor['name']}** · {' → '.join([*path, campus['name']])}")
    st.caption(corridor_config["transit_notice"])

