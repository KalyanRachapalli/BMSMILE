"""Ranked commute matches and the top mode recommendation."""

import streamlit as st

from config import MIN_ARRIVAL_OVERLAP
from core.consent import send_request
from core.matcher import find_matches
from core.profiles import get_profile
from core.recommender import recommend
from core.zones import CommuteNetwork


def render(user_id: int, network: CommuteNetwork) -> None:
    st.header("Find Matches")
    profile = get_profile(user_id)
    if profile is None:
        st.info("Save a commute profile to find matches.")
        return

    matches = find_matches(user_id, network, verified_only=True)
    recommendation = recommend(profile, matches, network)
    st.subheader("Recommended commute")
    st.write(f"**{recommendation.title}**")
    st.write(recommendation.reason)

    st.subheader("Compatible commuters")
    st.caption(
        f"Matches need at least {MIN_ARRIVAL_OVERLAP} minutes of arrival overlap. "
        "Sending a request gives consent to share your email when the other commuter accepts."
    )
    available = [match for match in matches if match.request_status is None]
    if not available:
        st.info("No new compatible commuters. Open Match requests to manage existing requests.")
    for match in available:
        with st.container(border=True):
            st.text(match.alias)
            start = f"{match.arrival_start // 60:02d}:{match.arrival_start % 60:02d}"
            end = f"{match.arrival_end // 60:02d}:{match.arrival_end % 60:02d}"
            st.caption(f"{match.zone_name} · Arrival {start}–{end} · {match.assessment.score:g}/100")
            st.write(" · ".join(match.assessment.reasons))
            if st.button("Send request and give consent", key=f"send_{match.user_id}"):
                if send_request(user_id, match.user_id, network=network, verified_only=True):
                    st.session_state["notice"] = "Request sent. Track the response on Match requests."
                    st.rerun()
                st.warning("This match is no longer available. Refresh the list and try again.")
