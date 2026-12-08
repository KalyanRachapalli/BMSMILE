"""Admin-only configuration. Reports require a separate moderator grant."""

from datetime import timedelta

import streamlit as st

from core import campus, safety, trips
from core.admin import pilot_corridors, set_pilot
from archive.streamlit_app.pages.commuter.mobility import action


def render(user_id, network):
    st.header("Campus operations")
    st.caption("Use only records supplied or approved by the institute. Reviews are manually recorded.")
    roster, stops, vehicles, dates, pilots, reports = st.tabs(["Campus roster","Pickup points","Vehicle reviews","Calendar","Corridor pilots","Restricted reports"])
    with roster:
        st.subheader("Import an approved roster")
        st.code("identity_id,email,category,active",language="text")
        st.caption("Category is student, faculty or staff. Use 1 for active or 0 for inactive. Rows omitted from an import are preserved.")
        file = st.file_uploader("Roster CSV",type=["csv"])
        if file:
            try:
                if file.size > 512_000:
                    raise ValueError("Roster files are limited to 512 KB.")
                content = file.getvalue().decode("utf-8-sig")
                preview = campus.roster_preview(content)
                st.write(f"{len(preview)} records passed format and duplicate checks.")
                counts = {name:sum(row[2] == name for row in preview) for name in sorted(campus.CATEGORIES)}
                st.dataframe([{"Category":key.capitalize(),"Rows":value} for key,value in counts.items()],hide_index=True)
                confirm = st.checkbox("I reviewed this approved roster and its updates")
                if st.button("Import roster",disabled=not confirm,type="primary"):
                    action(campus.import_roster,user_id,content)
            except (UnicodeError,ValueError) as error:
                st.error(str(error))
    with stops:
        st.subheader("Approved pickup and campus points")
        points = campus.stops(admin_id=user_id)
        for stop in points:
            left,right = st.columns([3,1])
            left.write(f"{stop['name']} · {stop['zone_name'] or 'Campus'} · {'Active' if stop['active'] else 'Inactive'}")
            label = "Deactivate" if stop["active"] else "Activate"
            if right.button(label,key=f"point_{stop['id']}"):
                action(campus.set_stop_active,user_id,stop["id"],not stop["active"])
        with st.form("campus_stop"):
            name = st.text_input("Approved stop name",max_chars=80)
            zone_ids = [None,*network.zones]
            zone = st.selectbox("Location type or zone",zone_ids,format_func=lambda key:network.zones[key]["name"] if key else "Campus point")
            coords = st.checkbox("Include approved coordinates")
            lat = st.number_input("Latitude, if approved",-90.0,90.0,format="%.6f")
            lon = st.number_input("Longitude, if approved",-180.0,180.0,format="%.6f")
            if st.form_submit_button("Add approved point"):
                action(campus.save_stop,user_id,name,zone,lat=lat if coords else None,lon=lon if coords else None)
    with vehicles:
        st.subheader("Record manual review")
        st.caption("Record reviews performed through the approved institutional process. This screen does not verify documents automatically.")
        records = campus.vehicles(user_id,review=True)
        if records:
            options = {row["id"]:row for row in records}
            with st.form("review_vehicle"):
                vehicle_id = st.selectbox("Vehicle",list(options),format_func=lambda key:f"{options[key]['model']} · {options[key]['colour']} · record {key}")
                vehicle_passed = st.checkbox("Vehicle review was completed",value=False)
                vehicle_date = st.date_input("Vehicle review valid through",trips.today()+timedelta(days=30),min_value=trips.today())
                licence_passed = st.checkbox("Licence review was completed",value=False)
                licence_date = st.date_input("Licence review valid through",trips.today()+timedelta(days=30),min_value=trips.today())
                if st.form_submit_button("Save review status"):
                    action(campus.review_vehicle,user_id,vehicle_id,vehicle_date if vehicle_passed else None,
                           licence_date if licence_passed else None)
        else:
            st.info("No vehicles have been submitted.")
    with dates:
        st.subheader("Academic calendar")
        for item in trips.calendar():
            st.write(f"{item['day']} · {item['label']} · {item['kind'].capitalize()}")
        with st.form("add_calendar"):
            day = st.date_input("Date",trips.today(),min_value=trips.today())
            title = st.text_input("Approved event name",max_chars=100)
            kind = st.selectbox("Calendar category",["holiday","exam","event","special","placement"])
            if st.form_submit_button("Save calendar entry"):
                action(trips.set_calendar,user_id,day,title,kind)
    with pilots:
        st.subheader("Corridor pilot designations")
        st.caption("Use the demand dashboard to choose pilots. Designations guide planning and do not restrict discovery.")
        for corridor in pilot_corridors(user_id):
            left,right = st.columns([3,1])
            left.write(f"{corridor['name']} · {'Active pilot' if corridor['active'] else 'No pilot'}")
            if right.button("End pilot" if corridor["active"] else "Activate pilot",key=f"pilot_{corridor['id']}"):
                action(set_pilot,user_id,corridor["id"],not corridor["active"])
    with reports:
        st.subheader("Restricted review queue")
        try:
            cases = safety.report_queue(user_id)
        except PermissionError:
            st.info("A separate moderation grant is required to see submitted reports.")
        else:
            if not cases:
                st.info("No reports have been submitted.")
            for case in cases:
                with st.expander(f"Report {case['id']} · {case['category']} · {case['state'].replace('_',' ')}"):
                    st.text(case["description"])
                    allowed = sorted(safety.OUTCOMES.get(case["state"],()))
                    if allowed:
                        with st.form(f"moderate_{case['id']}"):
                            state = st.selectbox("Review status",allowed)
                            outcome = st.text_area("Reviewed outcome",max_chars=500)
                            days = st.number_input("Restriction days, after resolution only",0,30)
                            if st.form_submit_button("Save restricted review"):
                                action(safety.moderate,user_id,case["id"],state,outcome,restrict_days=days)

