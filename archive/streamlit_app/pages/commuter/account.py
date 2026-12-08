"""Streamlit registration, login, and account deletion forms."""

import sqlite3

import streamlit as st

from config import COLLEGE_EMAIL_DOMAIN
from core.auth import authenticate, delete_commuter, register_commuter
from core.security import session_epoch
from archive.streamlit_app.pages.public.privacy import PRIVACY_NOTICE

DATABASE_ERROR = "Could not access the account database. Try again in a moment."


def _start_session(user_id: int, *, registered: bool = False) -> None:
    epoch = session_epoch(user_id)
    st.session_state.clear()
    st.session_state["user_id"] = user_id
    st.session_state["session_epoch"] = epoch
    if registered:
        st.session_state["notice"] = "Account created. You’re signed in."


def _submit_sign_in() -> None:
    state = st.session_state
    password = state["sign_in_password"]
    state["sign_in_password"] = ""
    try:
        user_id = authenticate(state["sign_in_email"], password)
        if user_id is not None:
            _start_session(user_id)
            return
    except sqlite3.Error:
        state["sign_in_error"] = DATABASE_ERROR
        return
    state["sign_in_error"] = (
        "Sign-in failed. Check your full college email and password. "
        "If you’ve tried several times, wait five minutes before trying again."
    )


def _submit_registration() -> None:
    state = st.session_state
    password, confirmation = state["register_password"], state["register_confirmation"]
    state["register_password"] = ""
    state["register_confirmation"] = ""
    if password != confirmation:
        state["register_error"] = "The passwords do not match."
        return
    try:
        user_id = register_commuter(state["register_email"], password, state["register_consent"],
                                    phone=state["register_phone"])
    except ValueError as error:
        state["register_error"] = str(error)
    except sqlite3.Error:
        state["register_error"] = DATABASE_ERROR
    else:
        try:
            _start_session(user_id, registered=True)
        except sqlite3.Error:
            state["register_error"] = "Account created. Open Sign in to continue."


def render_sign_in() -> None:
    st.header("Sign in")
    with st.form("sign_in"):
        st.text_input("College email", placeholder=f"alias@{COLLEGE_EMAIL_DOMAIN}", max_chars=254, key="sign_in_email")
        st.text_input("Password", type="password", max_chars=72, key="sign_in_password")
        st.form_submit_button("Sign in", type="primary", on_click=_submit_sign_in)
    if error := st.session_state.pop("sign_in_error", None):
        st.error(error)


def render_register() -> None:
    st.header("Create a commuter account")
    st.info(PRIVACY_NOTICE)
    st.caption(f"Use your @{COLLEGE_EMAIL_DOMAIN} address. Creating an account signs you in automatically.")
    with st.form("register"):
        st.text_input(
            "College email", placeholder=f"alias@{COLLEGE_EMAIL_DOMAIN}", max_chars=254, key="register_email"
        )
        st.text_input("Phone number", placeholder="+919876543210", max_chars=32,
                      help="Use international format. No OTP or SMS is sent.", key="register_phone")
        st.text_input(
            "Password", type="password", max_chars=72, help="At least 10 characters, up to 72 UTF-8 bytes.",
            key="register_password",
        )
        st.text_input("Confirm password", type="password", max_chars=72, key="register_confirmation")
        st.checkbox("I have read the privacy notice and agree to store my commute profile.", key="register_consent")
        st.form_submit_button("Create account", type="primary", on_click=_submit_registration)
    if error := st.session_state.pop("register_error", None):
        st.error(error)


def render_account(user_id: int) -> None:
    st.header("Account")
    st.subheader("Delete my data")
    st.write("This permanently removes your account, commute profile, contact record, requests and impact records.")
    with st.form("delete_account", clear_on_submit=True):
        password = st.text_input("Current password", type="password", max_chars=72)
        confirm = st.checkbox("I want to permanently delete my account and its data.")
        submitted = st.form_submit_button("Delete my data")
    if submitted:
        if not confirm:
            st.error("Confirm that you want to delete your data.")
        elif not delete_commuter(user_id, password):
            st.error("Could not verify your password.")
        else:
            st.session_state.clear()
            st.session_state["notice"] = "Your account and its data were deleted."
            st.rerun()
