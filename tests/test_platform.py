"""Integration coverage for the dated campus mobility product."""

import json
import sqlite3
import smtplib
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

import config
from core import auth, bookings, campus, mail, notifications, phone, safety, security, trips
from core import clock
from core.admin import load_dashboard, published_dashboard
from core.db import database, initialize_database
from core.impact import estimate_range
from core.migrations import apply

DAY = date(2030, 1, 7)


def test_campus_clock_and_cross_midnight_trip_buffer(monkeypatch):
    local = datetime(2030, 1, 8, 0, 10, tzinfo=ZoneInfo(config.CAMPUS_TIMEZONE))
    monkeypatch.setattr(trips, "campus_now", lambda: local)
    monkeypatch.setattr(bookings, "campus_now", lambda: local)
    monkeypatch.setattr(safety, "campus_now", lambda: local)
    assert clock.window_at(DAY, 1420 + config.TRIP_BUFFER_MINUTES).date() == DAY + timedelta(days=1)
    assert trips.campus_now().date() == date(2030, 1, 8)
    assert safety._boarding_window({"day": str(DAY), "start_min": 1380, "end_min": 1420})
    later = local + timedelta(minutes=16)
    monkeypatch.setattr(safety, "campus_now", lambda: later)
    assert not safety._boarding_window({"day": str(DAY), "start_min": 1380, "end_min": 1420})


def test_unused_ride_deadline_and_detour_columns_are_removed(db_path):
    with database(db_path) as conn:
        for table in ("trips","commute_templates"):
            columns={row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            assert not {"deadline","detour_km"} & columns
        preferences={row["name"] for row in conn.execute("PRAGMA table_info(commuter_preferences)")}
        assert "preferred_detour_km" not in preferences
        assert "confirm_by" in {row["name"] for row in conn.execute("PRAGMA table_info(bookings)")}


def test_stop_suggestions_and_admin_merge_preserve_references(setup_platform, db_path):
    admin, (driver,rider,_,_), leg=setup_platform
    source=campus.save_stop(admin,"Central Bus Stop","hebbal",lat=13.0000,lon=77.0000,db_path=db_path)
    with database(db_path) as conn:
        target=conn.execute("INSERT INTO campus_stops(name,zone_id,lat,lon,active) VALUES (?,?,?,?,1)",
                            ("Central","hebbal",13.0002,77.0002)).lastrowid
        campus_source=conn.execute("INSERT INTO campus_stops(name,zone_id,active) VALUES ('Campus Entrance Old',NULL,1)").lastrowid
        campus_target=conn.execute("INSERT INTO campus_stops(name,zone_id,active) VALUES ('Campus Entrance',NULL,1)").lastrowid
    assert campus.stop_suggestions(driver,"Central","hebbal",db_path=db_path)[0]["id"]==source
    near=campus.stop_suggestions(driver,"Nearby landmark","hebbal",lat=13.0001,lon=77.0001,db_path=db_path)
    assert any(row["id"]==target and row["match_reason"]=="within 100 m" for row in near)
    with pytest.raises(ValueError,match="similar stop"):
        campus.save_stop(admin,"Central","hebbal",db_path=db_path)

    route=replace(leg,stop_id=source,stop_ids=(source,target),campus_id=campus_source)
    ride=trips.offer(driver,route,DAY,db_path=db_path)
    template=trips.offer(driver,route,DAY+timedelta(days=7),weekdays=127,db_path=db_path)
    bookings.request_seat(rider,ride,source,510,560,None,False,db_path)
    campus.save_preferences(driver,"both",127,None,10,True,source,db_path,preferred_campus_id=campus_source)
    with database(db_path) as conn:
        conn.execute("INSERT INTO web_saved_searches(user_id,title,criteria) VALUES (?,?,?)",
                     (rider,"Campus test",json.dumps({"stop_id":source,"campus_id":campus_source})))
    assert campus.merge_stops(admin,source,target,db_path)
    assert campus.merge_stops(admin,campus_source,campus_target,db_path)
    with database(db_path) as conn:
        assert tuple(conn.execute("SELECT stop_id,campus_id FROM trips WHERE id=?",(ride,)).fetchone())==(target,campus_target)
        assert [row[0] for row in conn.execute("SELECT stop_id FROM ride_stops WHERE ride_id=? ORDER BY sequence",(ride,))]==[target]
        assert conn.execute("SELECT stop_id FROM commute_templates WHERE id=?",(template,)).fetchone()[0]==target
        assert [row[0] for row in conn.execute("SELECT stop_id FROM template_stops WHERE template_id=? ORDER BY sequence",(template,))]==[target]
        assert conn.execute("SELECT pickup_stop_id FROM bookings WHERE trip_id=?",(ride,)).fetchone()[0]==target
        preferences=conn.execute("SELECT preferred_stop_id,preferred_campus_id FROM commuter_preferences WHERE user_id=?",(driver,)).fetchone()
        assert tuple(preferences)==(target,campus_target)
        criteria=json.loads(conn.execute("SELECT criteria FROM web_saved_searches WHERE user_id=?",(rider,)).fetchone()[0])
        assert criteria=={"stop_id":target,"campus_id":campus_target}
        assert conn.execute("SELECT count(*) FROM stop_merges").fetchone()[0]==2
        assert conn.execute("SELECT active FROM campus_stops WHERE id=?",(source,)).fetchone()[0]==0


@pytest.fixture
def setup_platform(monkeypatch, db_path, make_user, profile_factory):
    clock = datetime(2030, 1, 7, 8, 30, tzinfo=ZoneInfo(config.CAMPUS_TIMEZONE))
    monkeypatch.setattr(trips,"campus_now",lambda:clock)
    monkeypatch.setattr(bookings,"campus_now",lambda:clock)
    monkeypatch.setattr(safety,"campus_now",lambda:clock)
    monkeypatch.setattr(config,"REAL_TRIPS_ENABLED",True)
    monkeypatch.setenv("BMSMILES_SECRET","isolated-pytest-secret-with-more-than-32-characters")
    admin = make_user(admin=True)
    roster = ["identity_id,email,category,active"]
    people = []
    for index in range(4):
        email = f"dated{index}@{config.COLLEGE_EMAIL_DOMAIN}"
        user = make_user(profile_factory(alias=f"Dated {index}"),email=email)
        people.append(user)
        roster.append(f"SYN{index},{email},student,1")
        with database(db_path) as conn:
            conn.execute("INSERT INTO account_security(user_id,email_verified_at,adult_attested_at) VALUES (?,123,123)",(user,))
    campus.import_roster(admin,"\n".join(roster),db_path)
    stop = campus.save_stop(admin,"Synthetic test stop","hebbal",db_path=db_path)
    hub = campus.save_stop(admin,"Synthetic campus point",None,db_path=db_path)
    vid = campus.add_vehicle(people[0],"car","Fixture Car","Grey","TEST1234",3,"petrol",15,db_path)
    return admin,people,trips.Leg(vid,stop,hub,"inbound",510,560,2)


def test_commuter_can_offer_and_be_found_without_admin_vehicle_reviews(setup_platform, db_path, network):
    _, (driver, rider, *_), leg = setup_platform
    ride_id = trips.offer(driver, leg, DAY, db_path=db_path)
    matches = bookings.discover(
        rider, DAY, "inbound", leg.stop_id, 510, 560, None, False, network, db_path=db_path
    )
    assert [match["id"] for match in matches] == [ride_id]


def test_default_campus_hub_is_created_without_admin(db_path, network):
    from core.db import initialize_database
    initialize_database(db_path)
    with database(db_path) as conn:
        hubs = conn.execute(
            "SELECT name,lat,lon FROM campus_stops WHERE zone_id IS NULL AND active=1"
        ).fetchall()
    assert len(hubs) == 1
    assert hubs[0]["name"] == network.campus["name"]


def test_multi_stop_search_booking_capacity_and_direction(setup_platform, db_path, network, profile_factory):
    from core.profiles import save_profile
    admin, (driver, first, second, outsider), leg = setup_platform
    jakkur = campus.save_stop(admin, "Jakkur fixture", "jakkur", db_path=db_path)
    yelahanka = campus.save_stop(admin, "Yelahanka fixture", "yelahanka_new_town", db_path=db_path)
    spare = campus.save_stop(admin, "Other Jakkur fixture", "jakkur", db_path=db_path)
    for user, zone in [(driver, "jakkur"), (first, "jakkur"), (second, "yelahanka_new_town"), (outsider, "jakkur")]:
        save_profile(user, profile_factory(zone_id=zone), db_path)
    route = replace(leg, stop_id=jakkur, stop_ids=(jakkur, yelahanka))
    ride = trips.offer(driver, route, DAY, db_path=db_path)
    find = lambda rider, stop, way="inbound", day=DAY: bookings.discover(
        rider, day, way, stop, 510, 560, None, False, network, db_path=db_path
    )
    assert [x["score"] for x in find(first, jakkur)] == [100]
    assert [(x["pickup"], x["score"]) for x in find(second, yelahanka)] == [("Yelahanka fixture", 98)]
    assert not find(outsider, spare)
    assert not find(second, yelahanka, "outbound")
    for rider, stop in [(first, jakkur), (second, yelahanka)]:
        assert bookings.request_seat(rider, ride, stop, 510, 560, None, False, db_path)
        with database(db_path) as conn:
            booking = conn.execute("SELECT id,pickup_stop_id FROM bookings WHERE rider_id=?", (rider,)).fetchone()
        assert booking["pickup_stop_id"] == stop
        _, driver_view = bookings.my_journeys(driver, db_path=db_path)
        visible = next(row for row in driver_view if row["id"] == booking["id"])
        expected_sequence = 1 if stop == jakkur else 2
        assert (visible["stop_name"],visible["pickup_sequence"],visible["pickup_stop_count"]) == (
            "Jakkur fixture" if stop == jakkur else "Yelahanka fixture", expected_sequence, 2
        )
        bookings.act(driver, booking["id"], "accept", network=network, db_path=db_path)
    _, driver_bookings = bookings.my_journeys(driver, db_path=db_path)
    pickup_details = {(row["stop_name"], row["pickup_sequence"], row["pickup_stop_count"])
                      for row in driver_bookings if row["trip_id"] == ride}
    assert pickup_details == {("Jakkur fixture",1,2),("Yelahanka fixture",2,2)}
    assert not find(outsider, jakkur)
    with pytest.raises(ValueError, match="no longer fits"):
        bookings.request_seat(outsider, ride, jakkur, 510, 560, None, False, db_path)
    next_day = DAY + timedelta(days=1)
    with pytest.raises(ValueError, match="end there"):
        trips.offer(driver, replace(route, direction="outbound"), next_day, db_path=db_path)
    outbound = replace(route, stop_id=yelahanka, stop_ids=(yelahanka,jakkur), direction="outbound")
    reverse = trips.offer(driver, outbound, next_day, db_path=db_path)
    with database(db_path) as conn:
        assert trips.pickup_ids(conn, reverse) == (yelahanka,jakkur)


def test_rerequest_limits_and_response_replay(setup_platform, db_path, network):
    _, (driver, rider, declined, racer), leg = setup_platform
    ride = trips.offer(driver, leg, DAY, db_path=db_path)

    def request(user, token=None):
        return bookings.request_seat(user, ride, leg.stop_id, 510, 560, None, False, db_path, request_token=token)

    def latest(user):
        with database(db_path) as conn:
            return conn.execute("SELECT max(id) FROM bookings WHERE rider_id=?", (user,)).fetchone()[0]

    def search(user):
        return bookings.discover(user, DAY, "inbound", leg.stop_id, 510, 560, None, False, network, db_path=db_path)

    assert request(rider, "retry-same-action") and request(rider, "retry-same-action")
    assert not request(rider, "other-action")
    first = latest(rider)
    bookings.act(rider, first, "cancel", db_path=db_path)
    assert search(rider)
    for _ in range(3):
        assert request(rider)
        bookings.act(rider, latest(rider), "cancel", db_path=db_path)
    assert not search(rider)
    with pytest.raises(ValueError, match="limit"):
        request(rider)

    assert request(declined)
    bookings.act(driver, latest(declined), "decline", db_path=db_path)
    assert search(declined) and request(declined)
    bookings.act(declined, latest(declined), "cancel", db_path=db_path)
    assert not search(declined)
    with pytest.raises(ValueError, match="limit"):
        request(declined)
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _:request(racer), range(2))) == [False,True]


def test_confirmation_deadline_releases_capacity_and_notifies(setup_platform, db_path, network, monkeypatch):
    _, (driver, first, second, observer), leg = setup_platform
    now = trips.campus_now()
    ride = trips.offer(driver, leg, DAY, db_path=db_path)
    for rider in (first, second):
        assert bookings.request_seat(rider, ride, leg.stop_id, 510, 560, None, False, db_path)
    with database(db_path) as conn:
        ids = {row["rider_id"]:row["id"] for row in conn.execute("SELECT id,rider_id FROM bookings")}
    for rider in (first, second):
        bookings.act(driver, ids[rider], "accept", network=network, db_path=db_path)
    bookings.act(second, ids[second], "confirm", agree=True, db_path=db_path)
    with database(db_path) as conn:
        until = conn.execute("SELECT confirm_by FROM bookings WHERE id=?", (ids[first],)).fetchone()[0]
    assert until == int(now.timestamp()) + 15*60
    assert not bookings.discover(observer,DAY,"inbound",leg.stop_id,510,560,None,False,network,db_path=db_path)
    monkeypatch.setattr(bookings, "campus_now", lambda: now + timedelta(minutes=15))
    with pytest.raises(ValueError, match="deadline"):
        bookings.act(first, ids[first], "confirm", agree=True, db_path=db_path)
    bookings.expire(db_path)
    bookings.expire(db_path)
    with database(db_path) as conn:
        assert conn.execute("SELECT state FROM bookings WHERE id=?", (ids[first],)).fetchone()[0] == "expired"
        assert {row[0] for row in conn.execute("SELECT user_id FROM notifications WHERE event_key=?",
                                               (f"confirm-expired:{ids[first]}",))} == {driver,first}
    assert bookings.discover(observer,DAY,"inbound",leg.stop_id,510,560,None,False,network,db_path=db_path)[0]["available"] == 1
    assert bookings.confirmation_deadline({"day":str(DAY+timedelta(days=1)),"start_min":510}) == int((now+timedelta(hours=6,minutes=15)).timestamp())
    assert bookings.confirmation_deadline({"day":str(DAY),"start_min":660}) == int((now+timedelta(minutes=90)).timestamp())


def test_unresolved_bookings_close_and_notify(setup_platform, db_path, network, monkeypatch):
    _, (driver, rider, second_rider, _), leg = setup_platform
    ride = trips.offer(driver, leg, DAY, db_path=db_path)
    ids = {}
    for person in (rider, second_rider):
        assert bookings.request_seat(person, ride, leg.stop_id, 510, 560, None, False, db_path)
        ids[person] = bookings.my_journeys(person, db_path=db_path)[1][0]["id"]
        bookings.act(driver, ids[person], "accept", network=network, db_path=db_path)
        bookings.act(person, ids[person], "confirm", agree=True, db_path=db_path)

    # One confirmed commuter never boards. The other boards but neither party
    # verifies arrival. Advance the application clock through each cutoff.
    monkeypatch.setattr(safety, "campus_now", lambda: datetime(2030, 1, 7, 8, 30, tzinfo=ZoneInfo(config.CAMPUS_TIMEZONE)))
    code = safety.issue_boarding(rider, ids[rider], db_path)
    assert safety.confirm_boarding(driver, ids[rider], code, db_path)
    with database(db_path) as conn:
        assert conn.execute("SELECT state FROM bookings WHERE id=?", (ids[rider],)).fetchone()[0] == "boarded"

    monkeypatch.setattr(bookings, "campus_now", lambda: datetime(2030, 1, 7, 10, 6, tzinfo=ZoneInfo(config.CAMPUS_TIMEZONE)))
    bookings.expire(db_path)
    with database(db_path) as conn:
        assert conn.execute("SELECT state FROM bookings WHERE id=?", (ids[second_rider],)).fetchone()[0] == "expired_unresolved"
        assert conn.execute("SELECT state FROM bookings WHERE id=?", (ids[rider],)).fetchone()[0] == "boarded"
        assert {row[0] for row in conn.execute("SELECT user_id FROM notifications WHERE event_key=?", (f"expired_unresolved:{ids[second_rider]}",))} == {driver, second_rider}

    monkeypatch.setattr(bookings, "campus_now", lambda: datetime(2030, 1, 7, 14, 31, tzinfo=ZoneInfo(config.CAMPUS_TIMEZONE)))
    bookings.expire(db_path)
    with database(db_path) as conn:
        assert conn.execute("SELECT state FROM bookings WHERE id=?", (ids[rider],)).fetchone()[0] == "completed_unverified"
        assert {row[0] for row in conn.execute("SELECT user_id FROM notifications WHERE event_key=?", (f"completed_unverified:{ids[rider]}",))} == {driver, rider}
    with pytest.raises(ValueError, match="after both participants"):
        safety.rate(rider, ids[rider], 5, db_path)
    assert safety.report(rider, ids[rider], "Other concern", "No arrival was confirmed.", db_path)


def test_phone_sharing_is_mutual_separate_and_cleared_on_block_or_cancel(setup_platform,db_path,network):
    _,(driver,rider,_,second_rider),leg=setup_platform
    ride=trips.offer(driver,leg,DAY,db_path=db_path)
    for person in (rider,second_rider):
        bookings.request_seat(person,ride,leg.stop_id,510,560,None,False,db_path)
    with database(db_path) as conn:
        ids={row["rider_id"]:row["id"] for row in conn.execute("SELECT id,rider_id FROM bookings")}
    for person in (rider,second_rider):
        bookings.act(driver,ids[person],"accept",network=network,db_path=db_path)
        bookings.act(person,ids[person],"confirm",agree=True,db_path=db_path)
    phone.save_phone(driver,"+91 98765 43210",db_path)
    phone.save_phone(rider,"+919876543211",db_path)
    phone.save_phone(second_rider,"+919876543212",db_path)
    with pytest.raises(ValueError,match="international phone"):
        phone.save_phone(rider,"not a phone",db_path)
    phone.consent(driver,ids[rider],True,db_path)
    assert phone.shared_phone(driver,ids[rider],db_path) is None
    phone.consent(rider,ids[rider],True,db_path)
    assert phone.shared_phone(driver,ids[rider],db_path)=="+919876543211"
    assert phone.shared_phone(rider,ids[rider],db_path)=="+919876543210"
    with database(db_path) as conn:
        booking=conn.execute("SELECT driver_consent_at,rider_consent_at FROM bookings WHERE id=?",(ids[rider],)).fetchone()
        assert tuple(booking)==(None,None)  # Phone consent does not grant email consent.
    safety.set_block(driver,rider,db_path=db_path)
    assert phone.shared_phone(driver,ids[rider],db_path) is None
    with database(db_path) as conn:
        assert conn.execute("SELECT count(*) FROM booking_phone_consents WHERE booking_id=?",(ids[rider],)).fetchone()[0]==0

    phone.consent(driver,ids[second_rider],True,db_path)
    phone.consent(second_rider,ids[second_rider],True,db_path)
    assert phone.shared_phone(driver,ids[second_rider],db_path)=="+919876543212"
    bookings.act(driver,ids[second_rider],"cancel",reason="Schedule changed",db_path=db_path)
    assert phone.shared_phone(driver,ids[second_rider],db_path) is None
    with database(db_path) as conn:
        assert conn.execute("SELECT count(*) FROM booking_phone_consents WHERE booking_id=?",(ids[second_rider],)).fetchone()[0]==0


def test_editing_validates_and_notifies_affected_pending_requests(setup_platform, db_path, network):
    _, (driver, rider, other, _), leg = setup_platform
    ride = trips.offer(driver, leg, DAY, db_path=db_path)
    changed = replace(leg, end_min=570)
    trips.edit_dated(driver, ride, changed, db_path)
    assert bookings.request_seat(rider,ride,leg.stop_id,510,560,None,False,db_path)
    pending = trips.edit_requests(driver,ride,db_path)
    assert len(pending) == 1
    with pytest.raises(PermissionError):
        trips.edit_requests(other,ride,db_path)
    trips.edit_dated(driver, ride, changed, db_path)  # No-op preserves the request.
    with pytest.raises(ValueError, match="Review the list"):
        trips.edit_dated(driver,ride,leg,db_path)
    trips.edit_dated(driver,ride,leg,db_path,cancel_request_ids=[pending[0]["id"]])
    with database(db_path) as conn:
        assert conn.execute("SELECT state FROM bookings WHERE id=?", (pending[0]["id"],)).fetchone()[0] == "cancelled"
        assert conn.execute("SELECT 1 FROM notifications WHERE user_id=? AND event_key LIKE 'driver-edit:%'", (rider,)).fetchone()
    assert bookings.request_seat(other,ride,leg.stop_id,510,560,None,False,db_path)
    identifier = trips.edit_requests(driver,ride,db_path)[0]["id"]
    bookings.act(driver,identifier,"accept",network=network,db_path=db_path)
    with pytest.raises(ValueError, match="accepted"):
        trips.edit_dated(driver,ride,changed,db_path)
    bookings.act(other,identifier,"confirm",agree=True,db_path=db_path)
    with pytest.raises(ValueError, match="confirmed"):
        trips.edit_dated(driver,ride,changed,db_path)


def test_queued_ride_emails_and_background_reminders(setup_platform, db_path, network, monkeypatch):
    _, (driver,rider,quiet,_), leg = setup_platform
    monkeypatch.setattr(security,"smtp_configured",lambda:True)
    sent = []

    def send(*args):
        sent.append(args)
        raise OSError("simulated relay failure")

    monkeypatch.setattr(security,"deliver_email",send)
    monkeypatch.setattr(notifications,"campus_now",trips.campus_now)
    notifications.save(driver,True,500,600,db_path)
    notifications.save(quiet,True,db_path=db_path,email_notifications=False)
    ride = trips.offer(driver,leg,DAY,db_path=db_path)
    assert bookings.request_seat(rider,ride,leg.stop_id,510,560,None,False,db_path)
    with database(db_path) as conn:
        identifier = conn.execute("SELECT id FROM bookings").fetchone()[0]
    bookings.act(driver,identifier,"accept",network=network,db_path=db_path)
    bookings.act(rider,identifier,"confirm",agree=True,db_path=db_path)
    notifications.maybe_remind(db_path=db_path)
    notifications.maybe_remind(db_path=db_path)
    with database(db_path) as conn:
        reminder_users = {row[0] for row in conn.execute(
            "SELECT user_id FROM notifications WHERE event_key LIKE 'reminder:%'")}
        assert reminder_users == {rider}  # driver is in quiet hours; rider is not
        for i,event in enumerate(("decline","driver-cancel","cancel","no-show","driver-edit")):
            trips.notify(conn,rider,f"{event}:test{i}","Test notice")
        trips.notify(conn,quiet,"accept:opt-out","Test notice")
        assert conn.execute("SELECT count(*) FROM notification_email_outbox").fetchone()[0] == 7
        assert not conn.execute("""SELECT 1 FROM notification_email_outbox o
            JOIN notifications n ON n.id=o.notification_id WHERE n.user_id=?""", (quiet,)).fetchone()
    assert not sent
    mail.deliver_due(db_path,limit=1)
    assert len(sent) == 1
    with database(db_path) as conn:
        assert conn.execute("SELECT status,attempts FROM notification_email_outbox ORDER BY notification_id").fetchone()[:] == ("pending",1)
        assert conn.execute("SELECT state FROM bookings WHERE id=?", (identifier,)).fetchone()[0] == "confirmed"


def test_smtp_failure_does_not_break_accept_or_driver_cancel(setup_platform,db_path,network,monkeypatch):
    driver,rider,_,_ = setup_platform[1]
    leg = setup_platform[2]
    monkeypatch.setattr(security,"smtp_configured",lambda:True)
    attempts=[]

    def fail_delivery(*args):
        attempts.append(args)
        raise smtplib.SMTPServerDisconnected("simulated SMTP outage")

    monkeypatch.setattr(security,"deliver_email",fail_delivery)
    ride=trips.offer(driver,leg,DAY,db_path=db_path)
    assert bookings.request_seat(rider,ride,leg.stop_id,510,560,None,False,db_path)
    with database(db_path) as conn:
        booking_id=conn.execute("SELECT id FROM bookings WHERE trip_id=?",(ride,)).fetchone()[0]

    bookings.act(driver,booking_id,"accept",network=network,db_path=db_path)
    with database(db_path) as conn:
        assert conn.execute("SELECT state FROM bookings WHERE id=?",(booking_id,)).fetchone()[0]=="accepted"
    assert attempts==[]  # accept only queues email; it never calls SMTP inline

    mail.deliver_due(db_path,limit=1)
    with database(db_path) as conn:
        assert conn.execute("SELECT state FROM bookings WHERE id=?",(booking_id,)).fetchone()[0]=="accepted"
    assert len(attempts)==1

    assert trips.cancel_trip(driver,ride,"Operator test cancellation",db_path)
    with database(db_path) as conn:
        assert conn.execute("SELECT state FROM bookings WHERE id=?",(booking_id,)).fetchone()[0]=="cancelled"
    mail.deliver_due(db_path,limit=1)
    with database(db_path) as conn:
        assert conn.execute("SELECT state FROM bookings WHERE id=?",(booking_id,)).fetchone()[0]=="cancelled"
        failed_events={row[0] for row in conn.execute("""
            SELECT n.event_key FROM notification_email_outbox o
            JOIN notifications n ON n.id=o.notification_id WHERE o.attempts=1
        """)}
    assert len(attempts)==2
    assert any(event.startswith("accept:") for event in failed_events)
    assert any(event.startswith("driver-cancel:") for event in failed_events)


def test_original_is_not_the_default_and_unsupported_migration_is_rejected(tmp_path):
    assert config.DB_PATH.resolve() != config.ORIGINAL_DB_PATH.resolve()
    path = tmp_path/"version.db"
    initialize_database(path)
    with database(path) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        conn.execute("INSERT INTO schema_version(version) VALUES (99)")
    with pytest.raises(ValueError,match="Unsupported"):
        initialize_database(path)


def test_migration_rolls_back_failed_version(tmp_path):
    (tmp_path/"001_first.sql").write_text("CREATE TABLE previous_record (id INTEGER);\n",encoding="utf-8")
    (tmp_path/"002_broken.sql").write_text("CREATE TABLE rolled_back (id INTEGER);\nSELECT invalid_name;\n",encoding="utf-8")
    conn = sqlite3.connect(":memory:")
    with pytest.raises(sqlite3.OperationalError):
        apply(conn,tmp_path)
    assert conn.execute("SELECT version FROM schema_version").fetchall() == [(1,)]
    assert conn.execute("SELECT 1 FROM sqlite_master WHERE name='rolled_back'").fetchone() is None
    conn.close()


def test_banned_new_password_and_login_lock_expiry(monkeypatch, make_user, db_path, test_password):
    user = make_user(email="lock.test@bmsit.in")
    with pytest.raises(ValueError,match="common"):
        auth.new_password_hash("Password123")
    now = [1800]
    monkeypatch.setattr(auth,"time",lambda:now[0])
    for _ in range(5):
        assert auth.authenticate("lock.test@bmsit.in","Wrong-Password-Example!",db_path) is None
    assert auth.authenticate("lock.test@bmsit.in",test_password,db_path) is None
    now[0] += 300
    assert auth.authenticate("lock.test@bmsit.in",test_password,db_path) == user
    with database(db_path) as conn:
        assert tuple(conn.execute("SELECT failed_logins,locked_until FROM account_security").fetchone()) == (0,0)


def test_verification_is_hashed_expires_and_cannot_be_reused(monkeypatch, make_user, db_path):
    monkeypatch.setenv("BMSMILES_SECRET","isolated-pytest-secret-with-more-than-32-characters")
    now = [2000]
    codes = []
    monkeypatch.setattr(security,"time",lambda:now[0])
    user = make_user()
    def capture(_address, code):
        codes.append(code)
    assert security.issue(user,"smtp",smtp_delivery=capture,db_path=db_path)
    with database(db_path) as conn:
        assert conn.execute("SELECT digest FROM verification_codes").fetchone()[0] != codes[0]
    with pytest.raises(ValueError,match="wait"):
        security.issue(user,"smtp",smtp_delivery=capture,db_path=db_path)
    for _ in range(5):
        assert not security.redeem(user,"incorrect",db_path=db_path)
    assert not security.redeem(user,codes[-1],db_path=db_path)
    now[0] += 61
    assert security.issue(user,"smtp",smtp_delivery=capture,db_path=db_path)
    now[0] += 900
    assert not security.redeem(user,codes[-1],db_path=db_path)
    assert security.issue(user,"smtp",smtp_delivery=capture,db_path=db_path)
    assert security.redeem(user,codes[-1],db_path=db_path)
    assert not security.redeem(user,codes[-1],db_path=db_path)


def test_roster_rejects_duplicates_and_unauthorized_import(make_user, db_path):
    user = make_user()
    header = "identity_id,email,category,active\n"
    row = "TEST123,roster.test@bmsit.in,student,1"
    with pytest.raises(ValueError,match="Duplicate"):
        campus.roster_preview(header+row+"\n"+row)
    with pytest.raises(PermissionError):
        campus.import_roster(user,header+row,db_path)


def test_two_wheeler_capacity_and_helmet_guards(db_path, setup_platform):
    admin,people,leg = setup_platform
    with pytest.raises(ValueError,match="one passenger"):
        campus.add_vehicle(people[0],"bike","Fixture Bike","Red","BIKE01",2,"petrol",45,db_path)
    vid = campus.add_vehicle(people[0],"bike","Fixture Bike","Red","BIKE02",1,"petrol",45,db_path)
    with pytest.raises(ValueError,match="helmets"):
        trips.offer(people[0],trips.Leg(vid,leg.stop_id,leg.campus_id,"inbound",510,560,1),DAY,db_path=db_path)


def test_recurring_generation_skips_holidays_and_stays_idempotent(setup_platform,db_path):
    admin,people,leg = setup_platform
    holiday = DAY+timedelta(days=7)
    trips.set_calendar(admin,holiday,"Synthetic holiday","holiday",db_path)
    template = trips.offer(people[0],leg,DAY,weekdays=1,db_path=db_path)
    assert trips.materialize(db_path) == 0
    with database(db_path) as conn:
        assert [tuple(row) for row in conn.execute("SELECT template_id,day FROM trips")] == [(template,DAY.isoformat())]
    trips.skip_day(people[0],template,DAY,db_path)
    assert trips.materialize(db_path) == 0
    assert bookings.my_journeys(people[0],db_path=db_path)[0][0]["status"] == "cancelled"


def test_date_direction_overlap_and_unverified_discovery(setup_platform,db_path,network,make_user):
    _,people,leg = setup_platform
    driver,rider,*_ = people
    trip = trips.offer(driver,leg,DAY,db_path=db_path)
    def find(user=rider, day=DAY, direction="inbound", start=545):
        return bookings.discover(user,day,direction,leg.stop_id,start,585,None,False,network,db_path=db_path)
    assert find()[0]["id"] == trip
    assert find()[0]["overlap"] == 15
    assert find(start=546) == []
    assert find(direction="outbound") == []
    assert find(day=DAY+timedelta(days=1)) == []
    with pytest.raises(PermissionError):
        find(user=make_user())


def test_concurrent_acceptance_cannot_overbook_and_cancel_releases(setup_platform,db_path,network):
    from dataclasses import replace
    _,people,leg = setup_platform
    driver,rider_a,rider_b,_ = people
    trip = trips.offer(driver,replace(leg,seats=1),DAY,db_path=db_path)
    for rider in (rider_a,rider_b):
        assert bookings.request_seat(rider,trip,leg.stop_id,510,550,None,False,db_path)
        assert not bookings.request_seat(rider,trip,leg.stop_id,510,550,None,False,db_path)
    ids = [b["id"] for b in bookings.my_journeys(driver,db_path=db_path)[1]]
    def accept(bid):
        try:
            return bookings.act(driver,bid,"accept",network=network,db_path=db_path)
        except ValueError:
            return False
    with ThreadPoolExecutor(2) as workers:
        results = list(workers.map(accept,ids))
    assert sorted(results) == [False,True]
    winner,loser = ids[results.index(True)],ids[results.index(False)]
    bookings.act(driver,winner,"cancel",db_path=db_path)
    assert accept(loser)


def test_group_requires_common_time_and_no_blocks(setup_platform,db_path,network):
    _,people,leg = setup_platform
    driver,a,b,c = people
    trip = trips.offer(driver,leg,DAY,db_path=db_path)
    assert bookings.request_seat(a,trip,leg.stop_id,510,532,None,False,db_path)
    assert bookings.request_seat(b,trip,leg.stop_id,538,560,None,False,db_path)
    assert bookings.request_seat(c,trip,leg.stop_id,510,532,None,False,db_path)
    assert len(bookings.group_options(driver,trip,db_path)[0][0]) == 2
    safety.set_block(a,c,db_path=db_path)
    assert all(len(names) == 1 for names,_ in bookings.group_options(driver,trip,db_path))


def test_boarding_completion_reporting_and_cost_snapshot(setup_platform,db_path,network,monkeypatch):
    admin,people,leg = setup_platform
    driver,rider,outsider,second_rider = people
    trip = trips.offer(driver,leg,DAY,db_path=db_path)
    bookings.request_seat(rider,trip,leg.stop_id,510,550,None,False,db_path)
    bookings.request_seat(second_rider,trip,leg.stop_id,510,550,None,False,db_path)
    with database(db_path) as conn:
        booking_ids = {row["rider_id"]:row["id"] for row in conn.execute("SELECT id,rider_id FROM bookings")}
    bid = booking_ids[rider]
    second_id = booking_ids[second_rider]
    assert bookings.shared_contact(driver,bid,db_path) is None
    with pytest.raises(PermissionError):
        bookings.act(outsider,bid,"accept",network=network,db_path=db_path)
    bookings.act(driver,bid,"accept",network=network,db_path=db_path)
    bookings.act(driver,second_id,"accept",network=network,db_path=db_path)
    amount = bookings.my_journeys(rider,db_path=db_path)[1][0]["fare_paise"]
    assert amount > 0
    bookings.act(rider,bid,"confirm",agree=True,db_path=db_path)
    bookings.act(second_rider,second_id,"confirm",agree=True,db_path=db_path)
    bookings.consent(rider,bid,True,db_path)
    assert bookings.shared_contact(driver,bid,db_path) is None
    bookings.consent(driver,bid,True,db_path)
    assert bookings.shared_contact(driver,bid,db_path) == "dated1@bmsit.in"
    bookings.consent(driver,bid,False,db_path)
    assert bookings.shared_contact(driver,bid,db_path) is None
    code = safety.issue_boarding(rider,bid,db_path)
    assert not safety.confirm_boarding(rider,bid,code,db_path)
    assert not safety.confirm_boarding(driver,bid,"incorrect",db_path)
    assert safety.confirm_boarding(driver,bid,code,db_path)
    assert not safety.confirm_boarding(driver,bid,code,db_path)
    assert not trips.cancel_trip(driver,trip,db_path=db_path)
    with pytest.raises(ValueError, match="unavailable"):
        bookings.act(driver,bid,"cancel",db_path=db_path)
    assert bookings.act(driver,second_id,"cancel",reason="Schedule changed",db_path=db_path)
    with database(db_path) as conn:
        assert conn.execute("SELECT state FROM bookings WHERE id=?", (second_id,)).fetchone()[0] == "cancelled"
        assert conn.execute("SELECT message FROM notifications WHERE user_id=? AND event_key=?",
                            (second_rider,f"driver-seat-cancel:{second_id}")).fetchone()[0].startswith("The driver cancelled")
    assert not safety.arrive(driver,bid,db_path)
    assert safety.arrive(rider,bid,db_path)
    assert not trips.cancel_trip(driver,trip,db_path=db_path)
    assert bookings.my_journeys(rider,db_path=db_path)[1][0]["fare_paise"] == amount
    assert safety.rate(rider,bid,4,db_path)
    case = safety.report(rider,bid,"Other concern","Synthetic report for the test.",db_path)
    with pytest.raises(PermissionError):
        safety.report_queue(admin,db_path)
    with database(db_path) as conn:
        conn.execute("INSERT INTO moderators VALUES (?)",(admin,))
    safety.moderate(admin,case,"under_review","Review opened",db_path=db_path)
    assert safety.report_queue(admin,db_path)[0]["state"] == "under_review"
    monkeypatch.setattr(config,"PAYMENT_RECORDING_ENABLED",True)
    safety.settlement(rider,bid,"payer_marked","cash",db_path)
    safety.settlement(driver,bid,"receipt_confirmed",db_path=db_path)
    assert safety.settlement_status(rider,bid,db_path)["state"] == "receipt_confirmed"


def test_block_clears_pairwise_consent_in_confirmed_journey(setup_platform,db_path,network):
    _,people,leg = setup_platform
    driver,rider,*_ = people
    trip = trips.offer(driver,leg,DAY,db_path=db_path)
    bookings.request_seat(rider,trip,leg.stop_id,510,550,None,False,db_path)
    bid = bookings.my_journeys(driver,db_path=db_path)[1][0]["id"]
    bookings.act(driver,bid,"accept",network=network,db_path=db_path)
    bookings.act(rider,bid,"confirm",agree=True,db_path=db_path)
    bookings.consent(driver,bid,True,db_path)
    bookings.consent(rider,bid,True,db_path)
    safety.block_booking(rider,bid,db_path)
    assert bookings.shared_contact(driver,bid,db_path) is None
    with database(db_path) as conn:
        assert tuple(conn.execute("SELECT driver_consent_at,rider_consent_at FROM bookings").fetchone()) == (None,None)
    safety.set_block(rider,driver,False,db_path)
    assert bookings.shared_contact(driver,bid,db_path) is None


def test_published_counts_round_after_threshold(make_user,profile_factory,db_path,network):
    admin = make_user(admin=True)
    for _ in range(15):
        make_user(profile_factory())
    raw = load_dashboard(admin,network,db_path)
    assert not published_dashboard(raw).shuttles
    make_user(profile_factory())
    published = published_dashboard(load_dashboard(admin,network,db_path))
    assert published.cells == ()
    assert published.shuttles and published.shuttles[0].commuters == 15
    assert set(published.zone_counts.values()) == {15}
    assert published.impact.adoption_rate is None


def test_impact_range_uses_per_person_detour_penalty():
    low,high = estimate_range(10,20,"petrol","carpool",2)
    assert high.fuel_saved_litres == 11
    assert low.fuel_saved_litres == pytest.approx(8.8)


def test_streamlit_visitor_and_commuter_navigation(db_path, make_user, test_password, monkeypatch):
    from streamlit.testing.v1 import AppTest
    import core.security
    from functools import partial
    # AppTest runs the script in-process as __main__. Its initialization resolves
    # patched module functions and never opens the bundled database.
    make_user(email="synthetic@bmsit.in")
    from archive.streamlit_app.pages.commuter import account as account_page, mobility
    import core.db
    monkeypatch.setattr(core.db,"initialize_database",partial(initialize_database,db_path))
    monkeypatch.setattr(core.db,"database",lambda path=db_path:database(path))
    monkeypatch.setattr(account_page,"authenticate",partial(auth.authenticate,db_path=db_path))
    monkeypatch.setattr(auth,"account_role",partial(auth.account_role,db_path=db_path))
    monkeypatch.setattr(core.security,"session_epoch",partial(core.security.session_epoch,db_path=db_path))
    monkeypatch.setattr(account_page,"session_epoch",partial(security.session_epoch,db_path=db_path))
    monkeypatch.setattr(bookings,"my_journeys",partial(bookings.my_journeys,db_path=db_path))
    monkeypatch.setattr(mobility,"identity_flags",lambda _user:(None,False))
    at = AppTest.from_file(config.PROJECT_DIR/"archive"/"streamlit_app"/"app.py",default_timeout=15).run()
    assert not at.exception
    assert at.title[0].value == "BMSMiles"
    at.text_input[0].set_value("synthetic@bmsit.in")
    at.text_input[1].set_value(test_password)
    at.button[0].click().run()
    assert not at.exception
    assert any(header.value == "Plan your campus commute" for header in at.header)


def test_two_wheeler_booking_requires_stored_passenger_helmet(setup_platform, db_path, network):
    admin,people,leg = setup_platform
    driver,rider,*_ = people
    vid = campus.add_vehicle(driver,"bike","Fixture Bike","Blue","BIKETEST",1,"petrol",40,db_path)
    bike_leg = trips.Leg(vid,leg.stop_id,leg.campus_id,"inbound",510,560,1,True)
    trip = trips.offer(driver,bike_leg,DAY,db_path=db_path)
    with pytest.raises(ValueError,match="no longer fits"):
        bookings.request_seat(rider,trip,leg.stop_id,510,550,"bike",False,db_path)
    assert bookings.request_seat(rider,trip,leg.stop_id,510,550,"bike",True,db_path)
    bid = bookings.my_journeys(driver,db_path=db_path)[1][0]["id"]
    bookings.act(driver,bid,"accept",network=network,db_path=db_path)
    bookings.act(rider,bid,"confirm",agree=True,db_path=db_path)


def test_calendar_change_preserves_confirmation_and_blocks_rematching(setup_platform, db_path, network):
    admin,people,leg = setup_platform
    driver,rider,other,_ = people
    trip = trips.offer(driver,leg,DAY,db_path=db_path)
    bookings.request_seat(rider,trip,leg.stop_id,510,550,None,False,db_path)
    bid = bookings.my_journeys(driver,db_path=db_path)[1][0]["id"]
    bookings.act(driver,bid,"accept",network=network,db_path=db_path)
    bookings.act(rider,bid,"confirm",agree=True,db_path=db_path)
    trips.set_calendar(admin,DAY,"Synthetic calendar change","event",db_path)
    row = bookings.my_journeys(rider,db_path=db_path)[1][0]
    assert row["state"] == "confirmed" and row["reconfirm"]
    assert not bookings.discover(other,DAY,"inbound",leg.stop_id,510,550,None,False,network,db_path=db_path)
    assert trips.reconfirm(driver,trip,db_path)
    assert bookings.discover(other,DAY,"inbound",leg.stop_id,510,550,None,False,network,db_path=db_path)


def test_demo_verification_code_provider_is_removed(setup_platform, monkeypatch, db_path):
    _,people,_ = setup_platform
    monkeypatch.setattr(config,"DEMO_MODE",True)
    with pytest.raises(ValueError,match="Only SMTP is supported"):
        security.issue(people[0],"demo",db_path=db_path)

