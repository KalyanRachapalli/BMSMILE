"""Transport dashboard for privacy-filtered demand and monthly impact."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from streamlit_folium import st_folium

from core.admin import DashboardData, load_dashboard, mobility_signals, published_dashboard
from core.zones import CommuteNetwork
from archive.streamlit_app.pages.admin.map import build_commute_map


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _time_window(start: int, window_minutes: int) -> str:
    return f"{_clock(start)}–{_clock(min(1440, start + window_minutes))}"


def build_arrival_histogram(arrival_counts: dict[int, int], window_minutes: int) -> go.Figure:
    starts = sorted(arrival_counts)
    windows = [_time_window(start, window_minutes) for start in starts]
    figure = go.Figure(go.Bar(
        x=[start + min(window_minutes, 1440 - start) / 2 for start in starts],
        y=[arrival_counts[start] for start in starts],
        width=[0.9 * min(window_minutes, 1440 - start) for start in starts],
        customdata=windows,
        marker_color="#22738B",
        hovertemplate="%{customdata}<br>Approx. %{y} visible commuters<extra></extra>",
    ))
    if starts:
        # Keep empty intervals as gaps without publishing them as zero-count cells.
        tick_step = max(window_minutes, 60)
        left = (starts[0] // tick_step) * tick_step
        right = min(1440, (starts[-1] // tick_step + 1) * tick_step)
        ticks = list(range(left, right + 1, tick_step))
        figure.update_xaxes(
            title="Arrival window start (local time)", range=[left, right],
            tickvals=ticks, ticktext=[_clock(tick) for tick in ticks],
        )
    figure.update_yaxes(title="Visible commuters", rangemode="tozero", tickformat="d")
    figure.update_layout(height=290, margin=dict(l=8, r=12, b=12, t=12))
    return figure


def _show_demand(data: DashboardData, network: CommuteNetwork) -> None:
    corridor_names = {corridor["id"]: corridor["name"] for corridor in network.corridors}
    if data.zone_counts:
        by_zone, by_corridor = st.columns(2)
        by_zone.subheader("Commuters by zone")
        zone_rows = [
            {"Zone": network.zones[zone_id]["name"], "Commuters": count}
            for zone_id, count in sorted(data.zone_counts.items(), key=lambda entry: (-entry[1], entry[0]))
        ]
        by_zone.dataframe(pd.DataFrame(zone_rows), hide_index=True)
        by_corridor.subheader("Commuters by corridor")
        corridor_rows = [
            {"Corridor": corridor_names[corridor_id], "Commuters": count}
            for corridor_id, count in sorted(data.corridor_counts.items(), key=lambda entry: (-entry[1], entry[0]))
        ]
        by_corridor.dataframe(pd.DataFrame(corridor_rows), hide_index=True)
        by_corridor.caption("A commuter can appear on more than one corridor.")
        st.subheader("Arrival-time histogram")
        st.plotly_chart(build_arrival_histogram(data.arrival_counts, data.window_minutes), config={"displayModeBar": False})
    else:
        st.info(f"Demand appears once at least {data.k} commuters share a zone and arrival bin.")

    st.subheader("Shuttle recommendations")
    st.caption(f"A corridor qualifies when one arrival bin exceeds {data.shuttle_threshold} visible commuters.")
    if data.shuttles:
        rows = [
            {
                "Corridor": corridor_names[shuttle.corridor_id],
                "Campus arrival": _time_window(shuttle.window_start, data.window_minutes),
                "Commuters": shuttle.commuters,
                "Recommendation": "Recommended shuttle route",
            }
            for shuttle in data.shuttles
        ]
        st.dataframe(pd.DataFrame(rows), hide_index=True)
    else:
        st.info("No visible arrival bin exceeds the shuttle threshold.")


def _show_impact(data: DashboardData) -> None:
    st.subheader("Monthly impact")
    st.caption(f"{data.month} · Estimates from mode-use reports by commuters in visible zone and arrival groups.")
    impact = data.impact
    litres, cost, emissions = st.columns(3)
    litres.metric("Fuel saved", "—" if impact.fuel_saved_litres is None else f"{impact.fuel_saved_litres:,.1f} L")
    cost.metric("Fuel cost saved", "—" if impact.savings_inr is None else f"₹{impact.savings_inr:,.0f}")
    emissions.metric("CO₂ avoided", "—" if impact.co2_saved_kg is None else f"{impact.co2_saved_kg:,.1f} kg")
    st.caption(
        f"Savings require at least {data.k} reporting commuters."
    )


def render(admin_id: int, network: CommuteNetwork, coordinate_notice: str) -> None:
    st.header("Transport dashboard")
    # Clicking refresh reruns the page and reads a new aggregate snapshot.
    st.button("Refresh dashboard")
    try:
        data = published_dashboard(load_dashboard(admin_id, network))
    except (PermissionError, ValueError) as error:
        st.error(str(error))
        return

    st.caption(
        f"Each commuter is counted in one {data.window_minutes}-minute bin by arrival window start. "
        f"All views use zone and time groups with at least {data.k} commuters."
    )
    st.caption("Published demand counts are approximate. Shuttle thresholds are applied before rounding.")
    view = st.radio("Dashboard view", ["Demand", "Commute map", "Impact", "Ride activity"], horizontal=True)
    # Folium needs a visible container when Leaflet measures the heatmap canvas.
    if view == "Demand":
        _show_demand(data, network)
    elif view == "Commute map":
        st.caption(coordinate_notice)
        st.caption("Dashed lines show illustrative corridors. Heat intensity reflects visible commuter counts at zone centroids.")
        st_folium(
            build_commute_map(network, data.zone_counts, approximate=True), height=520, use_container_width=True,
            returned_objects=[], key="admin_commute_map",
        )
    elif view == "Impact":
        _show_impact(data)
    else:
        queue, offers = mobility_signals(admin_id)
        st.metric("Approximate open dated offers", "—" if offers is None else offers)
        st.caption("Offer counts use upcoming, open journeys from groups of at least three drivers in the same profile zone and arrival bin.")
        st.subheader("Commute interest")
        if queue:
            st.dataframe([{"Zone":zone,"Direction":direction,"Window":_time_window(start,data.window_minutes),
                           "Approx. commuters":count} for zone,direction,start,count in queue], hide_index=True)
        else:
            st.info("Interest appears when at least three commuters share a zone, direction and time bin.")
