"""A commuter's editable profile."""

from datetime import time

import streamlit as st

from core.profiles import (
    CAMPUS_ROLES,
    FUELS,
    MAX_SEATS,
    TRAVEL_MODES,
    VEHICLES,
    CommuteProfile,
    get_profile,
    save_profile,
)


def _clock(minutes: int) -> time:
    return time((minutes // 60) % 24, minutes % 60)


def _minutes(value: time, *, end: bool = False) -> int:
    minutes = 60 * value.hour + value.minute
    return 1440 if end and minutes == 0 else minutes


def render(user_id: int, zones: list[dict]) -> None:
    st.header("Commute profile")
    st.caption("Other commuters see your alias, residential zone and arrival window.")
    zone_names = {zone["id"]: zone["name"] for zone in zones}
    zone_ids = list(zone_names)
    profile = get_profile(user_id) or CommuteProfile(
        alias="", campus_role="student", zone_id=zone_ids[0],
        arrival_start=510, arrival_end=540, departure_start=960, departure_end=990,
        current_mode="bus",
    )

    with st.form("commute_profile"):
        alias = st.text_input(
            "Display alias", value=profile.alias, max_chars=40,
            help="Use a nickname and keep your real name, address and contact details out of the alias.",
        )
        role_col, zone_col = st.columns(2)
        campus_role = role_col.selectbox(
            "Campus role", list(CAMPUS_ROLES), index=list(CAMPUS_ROLES).index(profile.campus_role),
            format_func=CAMPUS_ROLES.__getitem__,
        )
        zone_id = zone_col.selectbox(
            "Residential zone", zone_ids, index=zone_ids.index(profile.zone_id),
            format_func=zone_names.__getitem__,
        )

        st.subheader("Campus time windows")
        st.caption("Use local Bengaluru time. An end time of 00:00 means midnight at the end of the day.")
        left, right = st.columns(2)
        arrival_start = left.time_input("Arrival start", _clock(profile.arrival_start), step=300)
        arrival_end = right.time_input("Arrival end", _clock(profile.arrival_end), step=300)
        departure_start = left.time_input("Departure start", _clock(profile.departure_start), step=300)
        departure_end = right.time_input("Departure end", _clock(profile.departure_end), step=300)

        st.subheader("Travel and seating")
        current_mode = st.selectbox(
            "Current mode", list(TRAVEL_MODES), index=list(TRAVEL_MODES).index(profile.current_mode),
            format_func=TRAVEL_MODES.__getitem__,
        )
        vehicle_col, fuel_col, mileage_col = st.columns(3)
        vehicle_type = vehicle_col.selectbox(
            "Vehicle available", list(VEHICLES), index=list(VEHICLES).index(profile.vehicle_type),
            format_func=VEHICLES.__getitem__,
        )
        fuel_type = fuel_col.selectbox(
            "Fuel", list(FUELS), index=list(FUELS).index(profile.fuel_type),
            format_func=FUELS.__getitem__,
        )
        mileage = mileage_col.number_input(
            "Mileage (km/L)", min_value=0.1, value=profile.mileage_km_per_litre, step=0.5,
            help="Enter fuel and mileage if you selected a vehicle.",
        )
        left, right = st.columns(2)
        seats_offered = left.number_input(
            "Seats offered", min_value=0, max_value=MAX_SEATS, value=profile.seats_offered
        )
        seats_needed = right.number_input(
            "Seats needed", min_value=0, max_value=MAX_SEATS, value=profile.seats_needed
        )
        willing = st.checkbox("Open to switching travel mode", value=profile.willing_to_switch)
        submitted = st.form_submit_button("Save commute profile", type="primary")

    if submitted:
        updated = CommuteProfile(
            alias=alias, campus_role=campus_role, zone_id=zone_id,
            arrival_start=_minutes(arrival_start), arrival_end=_minutes(arrival_end, end=True),
            departure_start=_minutes(departure_start), departure_end=_minutes(departure_end, end=True),
            current_mode=current_mode, vehicle_type=vehicle_type, fuel_type=fuel_type,
            mileage_km_per_litre=mileage, seats_offered=seats_offered,
            seats_needed=seats_needed, willing_to_switch=willing,
        )
        try:
            save_profile(user_id, updated)
        except ValueError as error:
            st.error(str(error))
        else:
            st.success("Commute profile saved.")
