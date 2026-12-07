"""BMSMiles commuter screens backed by dated-journey services."""

from datetime import time, timedelta

import streamlit as st

import config
from core import bookings, campus, notifications, safety, security, trips
from core.db import database
from core.profiles import get_profile

WEEKDAYS = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
DIRECTIONS = {"inbound":"To campus","outbound":"From campus"}
KINDS = {None:"Any vehicle","car":"Car","bike":"Two-wheeler"}


def clock(value):
    return f"{value // 60:02d}:{value % 60:02d}"


def money(paise):
    return f"₹{paise / 100:,.2f}"


def minutes(value, *, end=False):
    minute = value.hour*60+value.minute
    return 1440 if end and minute == 0 else minute


def native_time(value):
    return time((value//60)%24,value%60)


def weekdays_mask(days):
    return sum(1 << WEEKDAYS.index(day) for day in days)


def action(fn, *args, rerun=True, **kwargs):
    try:
        result = fn(*args, **kwargs)
    except (ValueError, PermissionError) as error:
        st.error(str(error))
        return None
    if rerun and result is not False:
        st.session_state["notice"] = "Your changes were saved."
        st.rerun()
    return result


def window(key, start=510, end=540):
    left,right = st.columns(2)
    before = left.time_input("Window start", native_time(start), key=f"{key}_start")
    after = right.time_input("Window end", native_time(end), key=f"{key}_end")
    return minutes(before),minutes(after,end=True)


def profile_stops(user_id):
    profile = get_profile(user_id)
    if profile is None:
        return {},{}
    points = campus.stops()
    return ({point["id"]:point["name"] for point in points if point["zone_id"] == profile.zone_id},
            {point["id"]:point["name"] for point in points if point["zone_id"] is None})


def identity_flags(user_id):
    with database() as conn:
        record = security.account(conn,user_id)
        return record,security.eligible(conn,user_id)


def eligible_screen(user_id):
    _, allowed = identity_flags(user_id)
    if not allowed:
        st.info("Save your commute profile and finish campus verification in Account before using dated rides.")
        if not config.DEMO_MODE and not config.REAL_TRIPS_ENABLED:
            st.caption("Real-world ride operations are disabled for this installation.")
    return allowed


def home(user_id):
    st.header("Plan your campus commute")
    st.write("One campus. Shared journeys. Smarter commuting.")
    _, allowed = identity_flags(user_id)
    rides, rows = bookings.my_journeys(user_id)
    upcoming = next((row for row in rows if row["state"] in {"confirmed","boarded"}
                     and trips.is_future(row["day"],row["trip_end"])), None)
    if upcoming:
        st.subheader("Next confirmed journey")
        st.write(f"{upcoming['day']} · {DIRECTIONS[upcoming['direction']]} · {clock(upcoming['trip_start'])}–{clock(upcoming['trip_end'])}")
    else:
        st.info("Your next confirmed journey will appear here.")
    if any(row["state"] in {"requested","accepted"} for row in rows):
        st.write("You have an open seat request to check in My Trips.")
    if any(ride["status"] == "open" and trips.is_future(ride["day"],ride["end_min"]) for ride in rides):
        st.write("You have an upcoming ride offer. Check My Trips to manage it.")
    if not allowed:
        st.write("Start by saving your commute profile, then check your verification status in Account.")
    else:
        st.write("Use Find a Ride to see compatible journeys or Offer a Ride to publish an approved vehicle and pickup point.")


def identity(user_id):
    st.header("Verification and account security")
    record, allowed = identity_flags(user_id)
    st.write("Email verified" if record["email_verified_at"] else "Email ownership pending")
    if config.DEMO_MODE and record["demo_verified_at"]:
        st.caption("Synthetic demo verification recorded. This does not prove email ownership.")
    verified = record["roster_active"]
    st.write(f"Campus roster membership: {record['category'].capitalize()}" if verified else "No active campus roster membership")
    st.caption("Campus membership requires an administrator-supplied roster. Contact your platform administrator if you expect to be listed.")
    if config.REAL_TRIPS_ENABLED and not config.DEMO_MODE:
        if record["adult_attested_at"]:
            st.caption("Adult eligibility self-attestation recorded.")
        elif st.button("I confirm that I am 18 or older"):
            action(security.attest_adult,user_id)
    if allowed:
        st.success("Your account can participate in dated commutes.")
    provider = "demo" if config.DEMO_MODE else "smtp"
    if config.DEMO_MODE or security.smtp_configured():
        if st.button("Generate demo verification code" if config.DEMO_MODE else "Email a verification code"):
            def display(_email, code):
                st.session_state["demo_verification"] = code
            if action(security.issue,user_id,provider,demo_delivery=display,rerun=False):
                st.success("Demo code generated for this session." if config.DEMO_MODE else "Submitted to the configured email server.")
        if config.DEMO_MODE and st.session_state.get("demo_verification"):
            st.code(st.session_state["demo_verification"])
        with st.form("email_verification"):
            code = st.text_input("Six-digit verification code", max_chars=6)
            if st.form_submit_button("Verify"):
                if action(security.redeem,user_id,code,rerun=False):
                    st.session_state.pop("demo_verification",None)
                    st.rerun()
                else:
                    st.error("Check the code or request a new one when available.")
    else:
        st.info("Email delivery is not configured.")
    with st.form("password_change",clear_on_submit=True):
        current = st.text_input("Current password",type="password",max_chars=72)
        new = st.text_input("New password",type="password",max_chars=72)
        if st.form_submit_button("Change password"):
            if action(security.change_account,user_id,current,new_password=new,rerun=False):
                st.session_state.clear()
                st.rerun()
            st.error("The password could not be changed.")
    with st.expander("Deactivate account"):
        with st.form("deactivation",clear_on_submit=True):
            password = st.text_input("Current password",type="password",max_chars=72)
            confirm = st.checkbox("Close my upcoming commitments and turn off this account")
            if st.form_submit_button("Deactivate account"):
                if confirm and action(security.change_account,user_id,password,deactivate=True,rerun=False):
                    st.session_state.clear()
                    st.rerun()
                else:
                    st.error("Review the confirmation and current password.")


def recover():
    st.header("Recover access")
    if not security.smtp_configured():
        st.info("Self-service recovery is unavailable until email delivery is configured.")
        return
    with st.form("recover_send"):
        email = st.text_input("College email",max_chars=254)
        if st.form_submit_button("Request recovery code"):
            user_id = security.recovery_user(email)
            if user_id is not None:
                try:
                    security.issue(user_id,"smtp",purpose="recovery")
                except (ValueError,PermissionError):
                    pass
            st.info("If this address is eligible, use the recovery code from your mailbox.")
    with st.form("recover_reset",clear_on_submit=True):
        email = st.text_input("College email",max_chars=254)
        code = st.text_input("Recovery code",max_chars=6)
        password = st.text_input("New password",type="password",max_chars=72)
        if st.form_submit_button("Reset password"):
            user_id = security.recovery_user(email)
            if user_id is not None and action(security.redeem,user_id,code,new_password=password,rerun=False):
                st.success("Password changed. Sign in with your new password.")
            else:
                st.error("The recovery request could not be completed.")


def preferences(user_id):
    st.header("Commute preferences")
    if get_profile(user_id) is None:
        st.info("Save a commute profile first.")
        return
    record = campus.preferences(user_id)
    stops,_ = profile_stops(user_id)
    roles = ["both","rider","driver"]
    vehicles = list(KINDS)
    with st.form("commute_preferences"):
        role = st.selectbox("Commute role", roles, index=roles.index(record["role"]) if record else 0)
        active = [day for index,day in enumerate(WEEKDAYS) if (record["weekdays"] if record else 127) & (1 << index)]
        days = st.multiselect("Available days",WEEKDAYS,default=active)
        vehicle = st.selectbox("Preferred vehicle",vehicles,format_func=KINDS.get,index=vehicles.index(record["vehicle_kind"]) if record else 0)
        options = [None,*stops]
        preferred = record["preferred_stop_id"] if record and record["preferred_stop_id"] in stops else None
        stop = st.selectbox("Preferred pickup",options,format_func=lambda key:stops.get(key,"No preference"),index=options.index(preferred))
        wait = st.number_input("Preferred waiting time (minutes)",0,60,value=record["wait_minutes"] if record else 10)
        smoke = st.checkbox("Prefer smoke-free journeys",value=bool(record["no_smoking"]) if record else True)
        st.caption("Role, weekday and vehicle preferences affect matching. Other preferences are saved for coordination.")
        if st.form_submit_button("Save preferences",type="primary"):
            action(campus.save_preferences,user_id,role,weekdays_mask(days),vehicle,wait,smoke,stop)


def vehicles(user_id):
    st.header("My vehicles")
    rows = campus.vehicles(user_id)
    for row in rows:
        with st.container(border=True):
            st.subheader(row["model"])
            st.write(f"{KINDS[row['kind']]} · {row['colour']} · {row['passenger_capacity']} passenger seat(s)")
            st.caption(f"Vehicle review through {row['vehicle_review_until'] or 'pending'} · Licence review through {row['licence_review_until'] or 'pending'}")
    if not rows:
        st.info("Add a vehicle now or continue as a rider.")
    with st.form("new_vehicle",clear_on_submit=True):
        kind = st.selectbox("Vehicle type",["car","bike"],format_func=KINDS.get)
        model = st.text_input("Make and model",max_chars=80)
        colour = st.text_input("Colour",max_chars=32)
        registration = st.text_input("Registration identifier (private)",max_chars=26)
        seats = st.number_input("Permitted passenger seats, excluding driver",1,8)
        fuel = st.selectbox("Fuel",["petrol","diesel"])
        mileage = st.number_input("Mileage (km/L)",0.1,200.0,value=15.0)
        if st.form_submit_button("Add vehicle",type="primary"):
            action(campus.add_vehicle,user_id,kind,model,colour,registration,seats,fuel,mileage)


def _leg_input(available, stops, hubs, prefix, existing=None):
    vehicle_ids = list(available)
    stop_ids, hub_ids = list(stops),list(hubs)
    def index(options, name):
        return options.index(existing[name]) if existing and existing[name] in options else 0
    vehicle = st.selectbox("Vehicle",vehicle_ids,index=index(vehicle_ids,"vehicle_id"),format_func=available.get,key=f"{prefix}_vehicle")
    direction = st.selectbox("Direction",list(DIRECTIONS),index=index(list(DIRECTIONS),"direction"),format_func=DIRECTIONS.get,key=f"{prefix}_direction")
    stop = st.selectbox("Residential stop",stop_ids,index=index(stop_ids,"stop_id"),format_func=stops.get,key=f"{prefix}_stop")
    hub = st.selectbox("Campus point",hub_ids,index=index(hub_ids,"campus_id"),format_func=hubs.get,key=f"{prefix}_hub")
    start,end = window(prefix,existing["start_min"] if existing else 510,existing["end_min"] if existing else 540)
    seats = st.number_input("Offered passenger seats",1,8,value=existing["seats"] if existing else 1,key=f"{prefix}_seats")
    helmets = st.checkbox("Both driver and passenger will have helmets for a two-wheeler ride",value=bool(existing["helmets"]) if existing else False,key=f"{prefix}_helmets")
    deadline = st.checkbox("Record a hard inbound arrival deadline",value=bool(existing and existing["deadline"] is not None),key=f"{prefix}_has_deadline")
    cutoff = st.time_input("Inbound deadline if selected",native_time(existing["deadline"]) if existing and existing["deadline"] is not None else time(9,30),key=f"{prefix}_deadline")
    st.caption("Inbound windows refer to campus arrival. Outbound windows refer to campus departure. Travel times are unverified.")
    return trips.Leg(vehicle,stop,hub,direction,start,end,minutes(cutoff,end=True) if deadline else None,seats,helmets)


def offer(user_id):
    st.header("Offer a ride")
    if not eligible_screen(user_id):
        return
    stops,hubs = profile_stops(user_id)
    available = {row["id"]:f"{row['model']} · {KINDS[row['kind']]}" for row in campus.vehicles(user_id)
                 if row["active"] and row["vehicle_review_until"] and row["licence_review_until"]}
    if not available or not stops or not hubs:
        st.info("You need a reviewed vehicle, an approved pickup stop in your zone, and an approved campus point.")
        return
    with st.form("offer_trip"):
        day = st.date_input("First or only ride date",trips.today(),min_value=trips.today(),max_value=trips.today()+timedelta(days=365))
        days = st.multiselect("Recurring weekdays (leave empty for one ride)",WEEKDAYS)
        leg = _leg_input(available,stops,hubs,"offer")
        if st.form_submit_button("Publish ride or schedule",type="primary"):
            action(trips.offer,user_id,leg,day,weekdays=weekdays_mask(days))


def discover(user_id, network):
    st.header("Find a ride")
    if not eligible_screen(user_id):
        return
    stops,_ = profile_stops(user_id)
    if not stops:
        st.info("Your residential zone has no approved stop. You can still record commute interest below.")
    profile = get_profile(user_id)
    direction = st.radio("Direction",list(DIRECTIONS),format_func=DIRECTIONS.get,horizontal=True)
    prefs = campus.preferences(user_id)
    if stops:
        trip_day = st.date_input("Ride date",trips.today(),min_value=trips.today(),max_value=trips.today()+timedelta(days=365))
        preferred = prefs["preferred_stop_id"] if prefs else None
        stop_ids = list(stops)
        stop = st.selectbox("Your pickup or drop-off stop",stop_ids,format_func=stops.get,index=stop_ids.index(preferred) if preferred in stops else 0)
        start,end = window(f"find_{direction}",*( (profile.arrival_start,profile.arrival_end) if direction=="inbound" else (profile.departure_start,profile.departure_end) ))
        kind = st.selectbox("Vehicle preference",list(KINDS),format_func=KINDS.get)
        helmets = st.checkbox("I can bring or have access to a passenger helmet")
        page = st.number_input("Results page",min_value=1,value=1)
        st.caption("Offline discovery uses the same approved stop and at least 15 shared minutes. Road distance is estimated.")
        results = action(bookings.discover,user_id,trip_day,direction,stop,start,end,kind,helmets,network,page=page-1,rerun=False)
        if not results:
            st.info("No compatible rides on this page. Try widening your window, changing the date or recording commute interest.")
        for match in results or []:
            with st.container(border=True):
                st.subheader(match["alias"])
                st.write(f"{KINDS[match['kind']]} · {clock(match['start'])}–{clock(match['end'])} · {match['campus']}")
                st.caption(f"{match['available']} seat(s) available · {match['score']:g}/100 · {match['overlap']} shared minutes · Reviewed vehicle and licence")
                st.write(f"Estimated contribution {money(match['fare'])} · Approx. {match['distance']:.1f} km")
                with st.expander("Why it matches"):
                    st.write("You chose the same approved stop, direction and date. The journey window and available seats fit.")
                    st.write(f"The driver covers empty seats. A two-occupant comparison is {money(match['high'])}.")
                    if match["deadline"] is not None:
                        st.write(f"Driver’s campus deadline is {clock(match['deadline'])}. Offline travel time cannot guarantee it.")
                if st.button("Request a seat",key=f"book_{match['id']}",type="primary"):
                    action(bookings.request_seat,user_id,match["id"],stop,start,end,kind,helmets)
    with st.expander("Record commute interest"):
        with st.form("interest"):
            interest_start,interest_end = window("interest")
            days = st.multiselect("Available days",WEEKDAYS,default=WEEKDAYS[:5])
            if st.form_submit_button("Save commute interest"):
                action(trips.record_interest,user_id,direction,interest_start,interest_end,weekdays_mask(days))


def schedule(user_id):
    st.header("My recurring schedule")
    rows = trips.templates(user_id)
    if not rows:
        st.info("Create a recurring offer in Offer a Ride.")
    for row in rows:
        with st.container(border=True):
            days = ", ".join(day for index,day in enumerate(WEEKDAYS) if row["weekdays"] & (1 << index))
            st.write(f"{DIRECTIONS[row['direction']]} · {days} · {clock(row['start_min'])}–{clock(row['end_min'])}")
            if row["active"]:
                day = st.date_input("Skip one date",trips.today(),min_value=trips.today(),key=f"skip_date_{row['id']}")
                if st.button("Skip date",key=f"skip_{row['id']}"):
                    action(trips.skip_day,user_id,row["id"],day)
                if st.button("Stop future generation",key=f"stop_{row['id']}"):
                    action(trips.stop_template,user_id,row["id"])
            else:
                st.caption("Generation stopped. Dated rides already created remain in My Trips.")
    with st.expander("Campus calendar"):
        for entry in trips.calendar():
            st.write(f"{entry['day']} · {entry['label']}")


def my_trips(user_id, network):
    st.header("My trips")
    page = st.number_input("History page",min_value=1,value=1)
    offered,booked = bookings.my_journeys(user_id,page=page-1)
    if not offered and not booked:
        st.info("There are no trips on this page. Find a ride or publish your own offer to get started.")
    offers_tab,bookings_tab = st.tabs(["Offered journeys","Seat bookings"])
    with offers_tab:
        for trip in offered:
            tid = trip["id"]
            with st.expander(f"{trip['day']} · {DIRECTIONS[trip['direction']]} · {clock(trip['start_min'])} · {trip['status'].capitalize()}"):
                st.write(f"{trip['stop_name']} · {trip['campus_name']} · {trip['model']}")
                if trip["status"] != "open" or not trips.is_future(trip["day"],trip["end_min"]):
                    continue
                if trip["reconfirm"]:
                    st.warning("A calendar entry needs your reconfirmation.")
                    if st.button("Reconfirm this trip",key=f"reconfirm_{tid}"):
                        action(trips.reconfirm,user_id,tid)
                for names,overlap in bookings.group_options(user_id,tid):
                    st.write(f"Compatible request group · {', '.join(names)} · {overlap} shared minutes")
                stops,hubs = profile_stops(user_id)
                available = {v["id"]:v["model"] for v in campus.vehicles(user_id) if v["active"]}
                if available and stops and hubs:
                    with st.form(f"edit_{tid}"):
                        leg = _leg_input(available,stops,hubs,f"edit_{tid}",trip)
                        if st.form_submit_button("Save changes to this date"):
                            action(trips.edit_dated,user_id,tid,leg)
                with st.form(f"cancel_trip_{tid}"):
                    reason = st.text_input("Cancellation reason (optional)",max_chars=180)
                    confirmed = st.checkbox("Cancel this dated trip and notify affected riders")
                    if st.form_submit_button("Cancel dated trip"):
                        if confirmed:
                            if action(trips.cancel_trip,user_id,tid,reason) is False:
                                st.error("A boarded or completed trip cannot be cancelled.")
                        else:
                            st.error("Confirm the cancellation first.")
    with bookings_tab:
        for booking in booked:
            bid = booking["id"]
            driver = user_id == booking["driver_id"]
            state = booking["state"]
            with st.expander(f"{booking['day']} · {booking['peer_alias']} · {state.replace('_',' ').capitalize()}"):
                st.write(f"{DIRECTIONS[booking['direction']]} · {clock(booking['trip_start'])}–{clock(booking['trip_end'])} · {booking['campus_name']}")
                if booking["reconfirm"]:
                    st.warning("A calendar change requires the driver to reconfirm. Review the journey before travelling.")
                if booking["stop_name"]:
                    st.write(f"{booking['stop_name']} · {booking['colour']} {booking['model']}")
                if booking["fare_paise"] is not None:
                    st.caption(f"Agreed estimate {money(booking['fare_paise'])} per rider. The driver covers unfilled seats.")
                if state == "requested" and driver:
                    left,right = st.columns(2)
                    if left.button("Accept request",key=f"accept_trip_{bid}",type="primary"):
                        action(bookings.act,user_id,bid,"accept",network=network)
                    if right.button("Decline request",key=f"decline_trip_{bid}"):
                        action(bookings.act,user_id,bid,"decline")
                if state == "accepted" and not driver:
                    agree = st.checkbox("I agree to the journey details and the displayed cost estimate",key=f"agree_{bid}")
                    if st.button("Confirm seat",disabled=not agree,key=f"confirm_{bid}",type="primary"):
                        action(bookings.act,user_id,bid,"confirm",agree=agree)
                if state in {"requested","accepted","confirmed"}:
                    with st.form(f"cancel_seat_{bid}"):
                        reason = st.text_input("Cancellation reason (optional)",max_chars=180)
                        if st.form_submit_button("Cancel seat"):
                            action(bookings.act,user_id,bid,"cancel",reason=reason)
                if state in {"confirmed","boarded"}:
                    if email := bookings.shared_contact(user_id,bid):
                        st.text(email)
                    mine = booking["driver_consent_at"] if driver else booking["rider_consent_at"]
                    share = st.button("Withdraw contact consent" if mine else "Consent to share email with this person",key=f"consent_{bid}")
                    if share:
                        action(bookings.consent,user_id,bid,not bool(mine))
                if state == "confirmed":
                    if driver:
                        with st.form(f"boarding_{bid}"):
                            code = st.text_input("Rider’s boarding code",max_chars=6)
                            if st.form_submit_button("Confirm boarding"):
                                if action(safety.confirm_boarding,user_id,bid,code) is False:
                                    st.error("The code could not be accepted.")
                    elif st.button("Generate boarding code",key=f"code_{bid}"):
                        code = action(safety.issue_boarding,user_id,bid,rerun=False)
                        if code:
                            st.code(code)
                            st.caption("Show this one-time code in person to your driver. It expires in 15 minutes.")
                    if not trips.is_future(booking["day"],min(1440,booking["trip_end"]+config.TRIP_BUFFER_MINUTES)):
                        if st.button("Record no-show",key=f"absent_{bid}"):
                            action(bookings.act,user_id,bid,"no_show")
                if state == "boarded":
                    if st.button("Confirm my arrival",key=f"arrival_{bid}"):
                        if action(safety.arrive,user_id,bid) is False:
                            st.info("Your arrival is recorded. Waiting for the other participant.")
                if state == "completed":
                    with st.form(f"rating_{bid}"):
                        rating = st.select_slider("Private rating",options=[1,2,3,4,5],value=5)
                        if st.form_submit_button("Save rating"):
                            if action(safety.rate,user_id,bid,rating) is False:
                                st.info("You already rated this journey.")
                    _settlement(user_id,bid,driver)
                with st.form(f"report_{bid}"):
                    category = st.selectbox("Report category",safety.CATEGORIES)
                    description = st.text_area("What happened?",max_chars=1000)
                    if st.form_submit_button("Submit private report"):
                        action(safety.report,user_id,bid,category,description)
                if st.button("Block this commuter",key=f"block_{bid}"):
                    action(safety.block_booking,user_id,bid)


def _settlement(user_id, bid, driver):
    if not config.PAYMENT_RECORDING_ENABLED:
        st.caption("Manual settlement recording is disabled. BMSMiles does not process payments.")
        return
    record = safety.settlement_status(user_id,bid)
    if record:
        st.write(f"Reported settlement · {record['method'].upper()} · {record['state'].replace('_',' ')}")
        if record["state"] == "payer_marked":
            if driver and st.button("Confirm receipt",key=f"receipt_{bid}"):
                action(safety.settlement,user_id,bid,"receipt_confirmed")
            if st.button("Dispute settlement",key=f"dispute_{bid}"):
                action(safety.settlement,user_id,bid,"disputed")
    elif not driver:
        with st.form(f"settlement_{bid}"):
            method = st.selectbox("Payment method used outside BMSMiles",["cash","upi"])
            if st.form_submit_button("Mark payment made"):
                action(safety.settlement,user_id,bid,"payer_marked",method)
    st.caption("This is a manual record. No transaction is verified by BMSMiles.")


def inbox(user_id):
    st.header("Notifications")
    st.caption("Updates appear in the app when you open it. External delivery is unavailable.")
    current = notifications.preferences(user_id)
    with st.expander("Reminder preferences"):
        with st.form("reminder_prefs"):
            reminder = st.checkbox("Show reminders when I open the app",value=bool(current["reminders"]) if current else True)
            quiet = st.checkbox("Use quiet hours for reminders",value=bool(current and current["quiet_start"] is not None))
            start = st.time_input("Quiet hours start",native_time(current["quiet_start"]) if current and current["quiet_start"] is not None else time(22))
            end = st.time_input("Quiet hours end",native_time(current["quiet_end"]) if current and current["quiet_end"] is not None else time(6))
            if st.form_submit_button("Save reminder preferences"):
                action(notifications.save,user_id,reminder,minutes(start) if quiet else None,minutes(end) if quiet else None)
    if st.button("Mark all as read"):
        action(safety.mark_inbox_read,user_id)
    rows = safety.inbox(user_id)
    if not rows:
        st.info("Your trip and booking updates will appear here.")
    for row in rows:
        with st.container(border=True):
            st.write(row["message"])
            st.caption(f"{row['created_at']} UTC · {'Read' if row['read_at'] else 'Unread'}")


def safety_centre(user_id):
    st.header("Safety centre")
    st.info("Campus security alerts, emergency contact delivery and live tracking are unavailable. For an emergency, contact your local emergency services directly.")
    st.write("Meet at the approved public location, confirm the vehicle details, and share the one-time boarding code only in person. Two-wheeler rides require helmets for both people.")
    st.write("Use My Trips to report a concern about a booking. Only users with restricted moderation access can open reports.")
    st.subheader("Blocked commuters")
    rows = action(safety.block_list,user_id,rerun=False) or []
    if not rows:
        st.caption("No blocked commuters.")
    for peer,name in rows:
        st.text(name)
        if st.button("Unblock",key=f"unblock_{peer}"):
            action(safety.set_block,user_id,peer,False)

