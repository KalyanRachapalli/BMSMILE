"""Personal impact calculator and optional monthly self-report."""

import streamlit as st

import config
from core.bookings import completed_counts
from core.impact import (
    IMPACT_MODES,
    current_month,
    estimate_impact,
    estimate_range,
    get_monthly_impact,
    remove_monthly_impact,
    save_monthly_impact,
)
from core.profiles import MAX_SEATS, get_profile
from core.zones import CommuteNetwork


def render(user_id: int, network: CommuteNetwork) -> None:
    st.header("My Impact")
    profile = get_profile(user_id)
    if profile is None:
        st.info("Save a commute profile to estimate your monthly impact.")
        return

    counts = completed_counts(user_id)
    if counts:
        st.subheader("Completed shared journeys")
        st.metric("This campus month", counts.get(current_month(), 0))
        st.bar_chart({"Month":list(counts),"Journeys":list(counts.values())},x="Month",y="Journeys")
        st.caption("Journey counts come from mutual arrival confirmations. The figures below are modeled estimates.")

    distance = network.distance_km(profile.zone_id)
    baseline_fuel = profile.fuel_type or config.DEFAULT_BASELINE_FUEL
    mileage = profile.mileage_km_per_litre or config.DEFAULT_BASELINE_MILEAGE_KM_PER_LITRE
    baseline_source = "Vehicle from your profile" if profile.fuel_type else "Default solo vehicle"
    st.caption(
        f"{baseline_source} · {baseline_fuel.capitalize()} · {mileage:g} km/L · "
        f"{config.WORKING_DAYS_PER_MONTH} working days per month"
    )
    mode = st.selectbox("Compare with solo driving", list(IMPACT_MODES), format_func=IMPACT_MODES.__getitem__)
    group_size = config.DEFAULT_CARPOOL_SIZE
    if mode == "carpool":
        group_size = st.number_input("Carpool occupants including the driver", 2, MAX_SEATS + 1, group_size)

    estimate = estimate_impact(distance, mileage, baseline_fuel, mode, group_size)
    low, high = estimate_range(distance, mileage, baseline_fuel, mode, group_size, config.IMPACT_DETOUR_RATIO)
    cols = st.columns(4)
    cols[0].metric("Fuel cost saved", f"₹{estimate.savings_inr:,.2f}")
    cols[1].metric("Fuel saved", f"{estimate.fuel_saved_litres:,.2f} L")
    cols[2].metric("CO₂ avoided", f"{estimate.co2_saved_kg:,.2f} kg")
    cols[3].metric("Tree-years equivalent", f"{estimate.tree_years:.3f}")
    if mode == "carpool":
        st.info(f"Estimated range with {config.IMPACT_DETOUR_RATIO:.0%} to zero detour: "
                f"{low.fuel_saved_litres:.2f}–{high.fuel_saved_litres:.2f} L, "
                f"₹{low.savings_inr:,.2f}–₹{high.savings_inr:,.2f} and "
                f"{low.co2_saved_kg:.2f}–{high.co2_saved_kg:.2f} kg tailpipe CO₂ per month.")
    st.caption(
        "Monthly estimates cover private vehicle fuel and tailpipe CO₂. The headline figures and saved "
        "estimate use the no-detour scenario. Transit fares and operations are outside the model."
    )

    with st.expander("Formulas and assumptions", expanded=True):
        fuel_price = config.FUEL_PRICE_INR_PER_LITRE[baseline_fuel]
        co2_factor = config.CO2_KG_PER_LITRE[baseline_fuel]
        st.markdown(
            f"- **One-way road distance** = haversine(zone centroid, campus) × {config.ROAD_FACTOR:g}"
            f" = {distance:.2f} km\n"
            f"- **Monthly distance** = one-way distance × {config.TRIPS_PER_WORKING_DAY} trips/day × "
            f"{config.WORKING_DAYS_PER_MONTH} days = {estimate.monthly_km:.2f} km\n"
            f"- **Solo fuel** = monthly distance ÷ {mileage:g} km/L = {estimate.baseline_fuel_litres:.2f} L\n"
            f"- **Solo fuel cost** = solo fuel × ₹{fuel_price:g}/L\n"
            "- **Fuel saved** = solo fuel × savings share\n"
            f"- **Cost saved** = fuel saved × ₹{fuel_price:g}/L\n"
            f"- **CO₂ avoided** = fuel saved × {co2_factor:g} kg/L\n"
            f"- **Tree-years equivalent** = CO₂ avoided ÷ {config.TREE_KG_CO2_PER_YEAR:g} kg per tree-year"
        )
        if mode == "carpool":
            st.write(f"Carpool savings share = ({group_size} − 1) ÷ {group_size} = {estimate.savings_fraction:.1%}.")
        else:
            st.write("Savings share = 100% of the person's baseline private fuel for this mode.")
        st.caption(
            "Distances use approximate public centroids. Fuel prices are editable demo values in config.py. "
            "The tree comparison uses an illustrative urban-tree factor from the EPA's ten-year growth model."
        )
        st.markdown("[EPA tree equivalency method](https://www.epa.gov/energy/greenhouse-gas-equivalencies-calculator-calculations-and-references#trees)")

    month = current_month()
    st.subheader("Report mode use")
    st.caption(f"{month} · Saving records your selected mode and its estimated impact for the current month.")
    reported = st.checkbox("I used the selected mode for my commute this month.", key=f"adopt_{month}_{mode}")
    if st.button("Save monthly impact", disabled=not reported):
        if save_monthly_impact(user_id, month, estimate):
            st.success("Monthly impact saved.")
        else:
            st.error("Save a commute profile before recording monthly impact.")

    saved = get_monthly_impact(user_id, month)
    if saved is not None:
        st.write(
            f"Saved estimate · {IMPACT_MODES[saved['adopted_mode']]} · ₹{saved['savings_inr']:,.2f} fuel cost "
            f"· {saved['fuel_saved_litres']:,.2f} L fuel · {saved['co2_saved_kg']:,.2f} kg CO₂ avoided"
        )
        if st.button("Remove this month's report"):
            remove_monthly_impact(user_id, month)
            st.rerun()
