"""BMSMiles Streamlit application and role-aware navigation."""

import sqlite3
from time import monotonic

import streamlit as st

import config
from core import bookings, notifications, security, trips
from core.auth import account_role
from core.db import database, initialize_database
from core.zones import CommuteNetwork
from archive.streamlit_app.pages.admin import dashboard, operations
from archive.streamlit_app.pages.commuter import account, impact, matches, mobility, profile, requests
from archive.streamlit_app.pages.public import network, privacy


@st.cache_resource(show_spinner=False)
def initialize_app() -> tuple[dict, dict, bool]:
    zones, corridors = initialize_database()
    with database() as conn:
        return zones, corridors, security.is_synthetic(conn)


def main() -> None:
    st.set_page_config(page_title="BMSMiles · Campus Mobility",page_icon="🚗",layout="wide")
    st.markdown("""
        <style>
        .stMainBlockContainer {max-width: 75rem; padding-top: 2.4rem; padding-bottom: 3rem;}
        [data-testid="stSidebar"] {border-right: 1px solid rgba(105,61,70,.2);}
        [data-testid="stButton"] button, [data-testid="stFormSubmitButton"] button {min-height: 2.8rem;}
        button:focus-visible, a:focus-visible, input:focus-visible, textarea:focus-visible {
            outline: 2px solid #8a2033; outline-offset: 3px;
        }
        @media(max-width: 650px) {
            .stMainBlockContainer {padding: 2.5rem 1rem;}
            h1 {font-size: 2rem !important;}
        }
        @media(prefers-reduced-motion: reduce) {
            *, *::before, *::after {scroll-behavior: auto !important; animation-duration: .01ms !important;}
        }
        </style>
    """,unsafe_allow_html=True)
    st.title("BMSMiles")
    st.caption("Campus mobility · BMS Institute of Technology and Management, Bengaluru")
    try:
        zone_config, corridor_config, synthetic = initialize_app()
    except (OSError, ValueError, sqlite3.Error):
        st.error("Could not initialize the commute network. Run python -m core.db against your working database to diagnose it.")
        st.stop()
    if synthetic:
        st.warning("Synthetic demonstration. Use fictional commuter and vehicle information. Demo verification does not prove email ownership.")

    notice = st.session_state.pop("notice", None)
    if notice:
        st.success(notice)
    try:
        route(zone_config, corridor_config)
    except sqlite3.Error:
        st.error("The app could not access the database. Try again in a moment.")
    except (PermissionError, ValueError) as error:
        st.error(str(error))


def route(zone_config: dict, corridor_config: dict) -> None:
    user_id = st.session_state.get("user_id")
    role = account_role(user_id) if user_id is not None else None
    if user_id is not None and (role is None or security.session_epoch(user_id) != st.session_state.get("session_epoch")):
        st.session_state.clear()
        st.session_state["notice"] = "Your session ended. Sign in to continue."
        st.rerun()
    commute_network = CommuteNetwork.from_config(zone_config, corridor_config)
    public = {
        "Privacy by Design": privacy.render,
        "Zones and corridors": lambda: network.render(zone_config, corridor_config),
    }
    if role == "commuter":
        primary = {
            "Home": lambda: mobility.home(user_id),
            "Find a Ride": lambda: mobility.discover(user_id,commute_network),
            "Offer a Ride": lambda: mobility.offer(user_id),
            "My Trips": lambda: mobility.my_trips(user_id,commute_network),
            "My Schedule": lambda: mobility.schedule(user_id),
            "My Impact": lambda: impact.render(user_id,commute_network),
        }
        secondary = {
            "Commute profile": lambda: profile.render(user_id,zone_config["zones"]),
            "Commute preferences": lambda: mobility.preferences(user_id),
            "Vehicles": lambda: mobility.vehicles(user_id),
            "Notifications": lambda: mobility.inbox(user_id),
            "Safety Centre": lambda: mobility.safety_centre(user_id),
            "Account and verification": lambda: mobility.identity(user_id),
            "Delete my data": lambda: account.render_account(user_id),
            "Find Matches": lambda: matches.render(user_id,commute_network),
            "Match requests": lambda: requests.render(user_id),
            **public,
        }
    elif role == "admin":
        primary = {
            "Transport dashboard": lambda: dashboard.render(user_id,commute_network,zone_config["coordinate_notice"]),
            "Campus operations": lambda: operations.render(user_id,commute_network),
        }
        secondary = public
    else:
        primary = {"Sign in":account.render_sign_in,"Register":account.render_register,"Recover access":mobility.recover}
        secondary = public

    section = st.sidebar.radio("Section",["Commute" if role == "commuter" else "Overview","Tools and information"],
                               key=f"section_{role or 'visitor'}")
    pages = secondary if section == "Tools and information" else primary
    page = st.sidebar.radio("Page",list(pages),key=f"navigation_{role or 'visitor'}_{section}")
    if role is not None:
        if st.sidebar.button("Log out"):
            st.session_state.clear()
            st.rerun()
        if role == "commuter" and page in {"Home","Find a Ride","Offer a Ride","My Trips","My Schedule"}:
            _, eligible = mobility.identity_flags(user_id)
            if eligible and monotonic() >= st.session_state.get("next_schedule_refresh",0):
                trips.materialize()
                bookings.expire()
                notifications.maybe_remind(user_id)
                st.session_state["next_schedule_refresh"] = monotonic() + 120
    pages[page]()


if __name__ == "__main__":
    main()

