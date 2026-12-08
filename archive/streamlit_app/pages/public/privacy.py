"""Privacy notice and a plain-language explanation of stored data."""

import streamlit as st

from config import ADMIN_ARRIVAL_WINDOW_MINUTES, ANONYMITY_K

PRIVACY_NOTICE = (
    "We store your college email, password hash and phone number. Your commute profile uses a display "
    "alias, residential zone, and time windows. No phone OTP or SMS is sent. Both ride participants can "
    "see each other's phone number after the driver accepts a request; email still requires mutual consent."
)


def render() -> None:
    st.header("Privacy by Design")
    st.info(PRIVACY_NOTICE)
    st.subheader("What the app stores")
    st.markdown(
        "- A bcrypt password hash, account role, consent timestamp, college email and phone number. "
        "The email is in a separate contact table.\n"
        "- An alias, student or staff role, zone, arrival and departure windows, travel mode, "
        "and vehicle and seat preferences.\n"
        "- Match request status and consent timestamps. If you report a mode you used, "
        "the app stores that mode and your estimated monthly fuel savings and CO₂ avoided."
    )
    st.subheader("Location and contact sharing")
    st.write(
        "Choose a predefined zone. The app collects no street addresses, GPS, or live locations. "
        "Zone map points are public neighbourhood centroids."
    )
    st.write(
        "Eligible commuters see your alias, zone and arrival window. Sending a request records your consent. "
        "The other commuter must accept before either person can see the other's email. "
        "Withdrawing consent stops future in-app sharing. A person may keep contact information they already saw."
    )
    st.subheader("Admin access and account deletion")
    st.write(
        f"The dashboard includes zone and {ADMIN_ARRIVAL_WINDOW_MINUTES}-minute arrival groups "
        f"with at least {ANONYMITY_K} commuters. Charts, demand totals, heatmaps, and shuttle suggestions "
        "use those same groups. Admin accounts see aggregate data only."
    )
    st.write("Use Account → Delete my data to permanently delete your account and linked records.")
