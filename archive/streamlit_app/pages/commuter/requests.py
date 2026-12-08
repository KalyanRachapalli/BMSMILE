"""Match requests and consent-gated email sharing."""

from sqlite3 import Row

import streamlit as st

from core.consent import (
    get_shared_email,
    list_requests,
    respond_to_request,
    withdraw_consent,
)
from core.profiles import get_profile


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _show_peer(peer: Row) -> None:
    st.text(peer["alias"])
    start, end = _clock(peer["arrival_start"]), _clock(peer["arrival_end"])
    st.caption(f"{peer['zone_name']} · Arrival {start}–{end}")


def _refresh_after_change(saved: bool) -> None:
    if saved:
        st.rerun()
    st.warning("This request changed. Select Refresh requests to see the current status.")


def render(user_id: int) -> None:
    st.header("Match requests")
    st.caption("Sending or accepting a request gives permission to share your college email with that commuter.")
    if get_profile(user_id) is None:
        st.info("Save a commute profile to start matching.")
        return

    st.subheader("Your requests")
    # Clicking this button reruns the page and reads the latest requests from SQLite.
    st.button("Refresh requests")
    requests = list_requests(user_id)
    if not requests:
        st.info("No match requests yet.")
    for request in requests:
        request_id = request["id"]
        status = request["status"]
        with st.container(border=True):
            _show_peer(request)
            if status == "pending" and request["incoming"]:
                yes, no = st.columns(2)
                if yes.button("Accept and share email", key=f"accept_{request_id}", type="primary"):
                    _refresh_after_change(respond_to_request(user_id, request_id, True))
                if no.button("Decline", key=f"decline_{request_id}"):
                    _refresh_after_change(respond_to_request(user_id, request_id, False))
            elif status == "pending":
                st.write("Waiting for the other commuter to accept.")
                if st.button("Cancel request", key=f"cancel_{request_id}"):
                    _refresh_after_change(withdraw_consent(user_id, request_id))
            elif status == "accepted":
                email = get_shared_email(user_id, request_id)
                if email:
                    st.caption("Shared college email")
                    st.text(email)
                    if st.button("Withdraw consent", key=f"withdraw_{request_id}"):
                        _refresh_after_change(withdraw_consent(user_id, request_id))
            else:
                st.write("Closed. Contact sharing is off.")

