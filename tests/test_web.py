"""HTTP regression tests for the React application's service boundary."""
from dataclasses import asdict
from datetime import timedelta
from fastapi.testclient import TestClient
import pytest
import config
from core import campus, security, trips
from core.db import database
from backend.main import create_app

ORIGIN = "http://127.0.0.1:8501"
API = "/api/v1"


def login(client, email, password):
    response = client.post(API+"/auth/login",json={"email":email,"password":password})
    assert response.status_code==200,response.text
    client.headers["X-CSRF-Token"]=response.json()["csrf"]
    return response


def test_register_signout_signin_and_csrf(db_path,test_password):
    with TestClient(create_app(db_path),headers={"Origin":ORIGIN}) as client:
        data={"email":"web-reg@"+config.COLLEGE_EMAIL_DOMAIN,"password":test_password,"consent":True}
        assert client.get(API+"/profile").status_code==401
        assert client.post(API+"/auth/register",json=data,headers={"Origin":"https://invalid.example"}).status_code==403
        created=client.post(API+"/auth/register",json=data)
        assert created.status_code==201,created.text
        assert "HttpOnly" in created.headers["Set-Cookie"] and "SameSite=lax" in created.headers["Set-Cookie"]
        assert client.get(API+"/auth/session").json()["role"]=="commuter"
        assert client.post(API+"/auth/logout").status_code==403
        client.headers["X-CSRF-Token"]=created.json()["csrf"]
        assert client.post(API+"/auth/logout").status_code==200
        assert client.get(API+"/auth/session").json() is None
        login(client,data["email"],test_password)
        assert client.get(API+"/admin/demand").status_code==403
        assert client.get(API+"/profile").headers["Cache-Control"]=="no-store"


def test_safety_contacts_are_public_and_only_show_valid_operator_settings(db_path,monkeypatch):
    monkeypatch.setattr(config,"CAMPUS_SECURITY_PHONE","+91 80 1234 5678")
    monkeypatch.setattr(config,"TRANSPORT_OFFICE_EMAIL","mobility@example.edu")
    with TestClient(create_app(db_path),headers={"Origin":ORIGIN}) as client:
        contacts=client.get(API+"/network").json()["safety_contacts"]
        assert contacts=={
            "india_emergency_phone":"112",
            "campus_security_phone":"+91 80 1234 5678",
            "transport_office_email":"mobility@example.edu",
        }
    monkeypatch.setattr(config,"CAMPUS_SECURITY_PHONE","not a phone")
    monkeypatch.setattr(config,"TRANSPORT_OFFICE_EMAIL","not-an-email")
    with TestClient(create_app(db_path),headers={"Origin":ORIGIN}) as client:
        contacts=client.get(API+"/network").json()["safety_contacts"]
        assert contacts=={
            "india_emergency_phone":"112",
            "campus_security_phone":None,
            "transport_office_email":None,
        }


def test_production_refuses_demo_and_synthetic_database(db_path,monkeypatch):
    monkeypatch.setenv("BMSMILES_ENV","production")
    monkeypatch.setenv("BMSMILES_SESSION_SECRET","s"*40)
    monkeypatch.setenv("BMSMILES_SECRET","c"*40)
    monkeypatch.setattr(config,"DEMO_MODE",True)
    with pytest.raises(RuntimeError,match="BMSMILES_DEMO"):
        with TestClient(create_app(db_path),headers={"Origin":ORIGIN}):
            pass
    monkeypatch.setattr(config,"DEMO_MODE",False)
    with database(db_path) as conn:
        conn.execute("INSERT INTO app_metadata VALUES ('dataset','synthetic')")
    with pytest.raises(RuntimeError,match="marked synthetic"):
        with TestClient(create_app(db_path),headers={"Origin":ORIGIN}):
            pass


def test_production_starts_with_random_secrets_and_institutional_data(db_path,monkeypatch,caplog):
    caplog.set_level("INFO")
    monkeypatch.setenv("BMSMILES_ENV","production")
    monkeypatch.setenv("BMSMILES_SESSION_SECRET","s"*40)
    monkeypatch.setenv("BMSMILES_SECRET","c"*40)
    monkeypatch.setattr(config,"DEMO_MODE",False)
    with TestClient(create_app(db_path),headers={"Origin":ORIGIN}) as client:
        assert client.get("/api/health").json()=={"status":"ok"}
    assert "BMSMiles mode=production dataset=institutional" in caplog.text


def test_identity_format_is_distinct_from_roster_membership(db_path,make_user,test_password):
    email="identity-check@"+config.COLLEGE_EMAIL_DOMAIN
    admin=make_user(admin=True,email="identity-admin@"+config.COLLEGE_EMAIL_DOMAIN)
    make_user(email=email)
    campus.import_roster(admin,f"identity_id,email,category,active\n1BY24CS001,{email},student,1",db_path)
    with TestClient(create_app(db_path),headers={"Origin":ORIGIN}) as client:
        login(client,email,test_password)
        invalid=client.post(API+"/verification/identity",json={"identity_id":"1AB24CS121"})
        assert invalid.status_code==422
        valid_but_unmatched=client.post(API+"/verification/identity",json={"identity_id":"1BY24CS002"})
        assert valid_but_unmatched.status_code==400
        matched=client.post(API+"/verification/identity",json={"identity_id":"  1by24cs001  "})
        assert matched.status_code==200,matched.text
        assert client.get(API+"/auth/session").json()["identity_id"]=="1BY24CS001"


def test_faculty_legacy_employee_identifier_remains_supported(db_path,make_user,test_password):
    email="faculty-identity@"+config.COLLEGE_EMAIL_DOMAIN
    admin=make_user(admin=True,email="faculty-admin@"+config.COLLEGE_EMAIL_DOMAIN)
    make_user(email=email)
    campus.import_roster(admin,f"identity_id,email,category,active\nemp_0042,{email},faculty,1",db_path)
    with TestClient(create_app(db_path),headers={"Origin":ORIGIN}) as client:
        login(client,email,test_password)
        response=client.post(API+"/verification/identity",json={"identity_id":"Emp_0042"})
        assert response.status_code==200,response.text
        assert client.get(API+"/auth/session").json()["identity_id"]=="EMP_0042"


def test_roster_identity_conflicts_ignore_case(db_path,make_user):
    admin=make_user(admin=True,email="identity-admin@"+config.COLLEGE_EMAIL_DOMAIN)
    campus.import_roster(admin,"identity_id,email,category,active\n1BY24CS001,first@bmsit.in,student,1",db_path)
    with pytest.raises(ValueError,match="different roster identity"):
        campus.import_roster(admin,"identity_id,email,category,active\n1by24cs001,second@bmsit.in,student,1",db_path)


@pytest.mark.parametrize("category,identity,profile_role", [
    (None, None, "student"),
    ("student", "1TEAI25CS001", "student"),
    ("faculty", "EMP_0042", "staff"),
    ("staff", "STAFF-045", "staff"),
])
def test_commute_setup_without_verification_saves_atomically(
    category, identity, profile_role, db_path, make_user, test_password
):
    email = f"setup-{category or 'no-roster'}@{config.COLLEGE_EMAIL_DOMAIN}"
    make_user(email=email)
    admin = make_user(admin=True)
    roster = f"identity_id,email,category,active\n{identity},{email},{category},"
    if category:
        campus.import_roster(admin, roster+"1", db_path)
    residential = campus.save_stop(admin, "Residential point", "hebbal", db_path=db_path)
    hub = campus.save_stop(admin, "Campus point", None, db_path=db_path)
    setup = {
        "profile": {
            "zone_id":"hebbal", "arrival_start":510, "arrival_end":555,
            "departure_start":960, "departure_end":1005, "current_mode":"bus",
        },
        "preferences": {
            "role":"both", "weekdays":31, "preferred_stop_id":residential,
            "preferred_campus_id":hub,
        },
    }
    with TestClient(create_app(db_path),headers={"Origin":ORIGIN}) as client:
        assert client.put(API+"/profile/setup", json=setup).status_code == 401
        before = login(client, email, test_password).json()
        assert before["college_email"] == email
        assert not before["campus_verified"] and not before["commute_configured"]
        assert client.put(API+"/profile/setup", json={
            **setup, "preferences":{**setup["preferences"], "preferred_campus_id":residential},
        }).status_code == 400
        assert client.get(API+"/profile").json() == {"profile":None,"preferences":None}
        result = client.put(API+"/profile/setup", json=setup)
        assert result.status_code == 200, result.text
        saved = client.get(API+"/profile").json()
        assert saved["profile"]["campus_role"] == profile_role
        for key, value in setup["preferences"].items():
            assert saved["preferences"][key] == value
        session = client.get(API+"/auth/session").json()
        assert not session["campus_verified"] and session["commute_configured"]
        assert session["identity_id"] is None
        search = {"day":trips.today().isoformat(),"direction":"inbound","stop_id":residential,"start":510,"end":540}
        assert client.post(API+"/rides/search",json=search).status_code == 403
        if category:
            campus.import_roster(admin, roster+"0", db_path)
            assert client.put(API+"/profile/setup", json=setup).status_code == 200
            assert client.get(API+"/profile").json()["profile"]["campus_role"] == profile_role


def test_unverified_search_rejected_and_demo_cannot_run_on_real_dataset(db_path,make_user,test_password,monkeypatch):
    email="unverified@"+config.COLLEGE_EMAIL_DOMAIN
    make_user(email=email)
    monkeypatch.setattr(config,"DEMO_MODE",True)
    with TestClient(create_app(db_path),headers={"Origin":ORIGIN}) as client:
        login(client,email,test_password)
        data={"day":trips.today().isoformat(),"direction":"inbound","stop_id":1,"start":510,"end":540}
        assert client.post(API+"/rides/search",json=data).status_code==403
        assert client.post(API+"/verification/issue").status_code==503
        assert client.get(API+"/network").json()["demo_codes"] is False


def test_commuters_can_add_residential_stops_without_admin_approval(db_path,make_user,test_password):
    email = "shared-pickup@"+config.COLLEGE_EMAIL_DOMAIN
    make_user(email=email)
    app = create_app(db_path)
    path = API+"/pickup-stops"
    jakkur = {"zone_id":"jakkur", "name":"Example test landmark"}
    yelahanka = {"zone_id":"yelahanka_new_town", "name":"Another example landmark"}
    with TestClient(app,headers={"Origin":ORIGIN}) as client:
        assert client.post(path,json=jakkur).status_code == 401
        login(client,email,test_password)
        assert client.post(path,json=jakkur).status_code == 403
        with database(db_path) as conn:
            conn.execute("INSERT INTO app_metadata VALUES ('dataset','synthetic')")
        assert client.post(API+"/admin/stops",json=jakkur).status_code == 403
        assert client.post(path,json={**jakkur,"zone_id":None}).status_code == 422
        assert client.post(path,json={**jakkur,"zone_id":"unknown"}).status_code == 400
        assert client.post(path,json=jakkur,headers={"X-CSRF-Token":"invalid"}).status_code == 403
        created = client.post(path,json=jakkur)
        assert created.status_code == 201,created.text
        assert client.post(path,json={**jakkur,"name":"  EXAMPLE   TEST LANDMARK "}).json() == created.json()
        assert client.post(path,json=yelahanka).status_code == 201
        stops = client.get(API+"/network").json()["stops"]
        assert [(stop["zone_id"],stop["community_added"]) for stop in stops] == [
            ("yelahanka_new_town",1),("jakkur",1),
        ]
        assert all("created_by" not in stop for stop in stops)
        assert client.post(API+"/auth/logout").status_code == 200
        assert client.get(API+"/network").json()["stops"] == []


def test_full_dated_api_lifecycle(db_path,make_user,profile_factory,test_password,monkeypatch):
    monkeypatch.setattr(config,"DEMO_MODE",True)
    monkeypatch.setenv("BMSMILES_SECRET","test-secret-for-verification-codes-00000000")
    domain=config.COLLEGE_EMAIL_DOMAIN
    driver_email,rider_email,admin_email=[f"web-{role}@{domain}" for role in ("driver","rider","admin")]
    driver=make_user(profile_factory(alias="Driver Test"),email=driver_email)
    rider=make_user(profile_factory(alias="Rider Test"),email=rider_email)
    admin=make_user(admin=True,email=admin_email)
    campus.import_roster(admin,f"identity_id,email,category,active\nWEB001,{driver_email},staff,1\nWEB002,{rider_email},student,1",db_path)
    hub=campus.save_stop(admin,"Synthetic campus test",None,db_path=db_path)
    with database(db_path) as conn:
        conn.execute("INSERT INTO app_metadata VALUES ('dataset','synthetic')")
    day=trips.today()+timedelta(days=1)
    with TestClient(create_app(db_path),headers={"Origin":ORIGIN}) as client:
        login(client,driver_email,test_password)
        created=client.post(API+"/pickup-stops",json={"name":"Synthetic residential test","zone_id":"hebbal"})
        assert created.status_code==201,created.text
        point=created.json()["id"]
        code=client.post(API+"/verification/issue").json()["demo_code"]
        assert len(code)==6
        assert client.post(API+"/verification/redeem",json={"code":code}).status_code==200
        assert client.post(API+"/verification/redeem",json={"code":code}).status_code==400
        new_vehicle=client.post(API+"/vehicles",json={"model":"Synthetic hatchback","kind":"car","colour":"Grey","registration":"SYNTH05","seats":2,"fuel":"petrol","mileage":15})
        assert new_vehicle.status_code==201,new_vehicle.text
        vid=new_vehicle.json()["id"]
        login(client,admin_email,test_password)
        assert client.put(API+f"/admin/vehicles/{vid}",json={"vehicle_until":day.isoformat(),"licence_until":day.isoformat()}).status_code==200
        aggregate=client.get(API+"/admin/demand").json()
        assert "cells" not in aggregate and "adoption_rate" not in aggregate["impact"]
        login(client,driver_email,test_password)
        offer=client.post(API+"/rides",json={"vehicle_id":vid,"stop_id":point,"campus_id":hub,"day":day.isoformat(),"direction":"inbound","start_min":510,"end_min":540,"seats":2})
        assert offer.status_code==201,offer.text
        ride=offer.json()["id"]
        login(client,rider_email,test_password)
        code=client.post(API+"/verification/issue").json()["demo_code"]
        assert client.post(API+"/verification/redeem",json={"code":code}).status_code==200
        hit=client.post(API+"/rides/search",json={"stop_id":point,"day":day.isoformat(),"direction":"inbound","start":510,"end":540,"minimum_seats":2,"sort":"cost"})
        assert hit.status_code==200,hit.text
        assert [entry["id"] for entry in hit.json()]==[ride]
        assert "email" not in str(hit.json()) and "registration" not in str(hit.json())
        path=API+f"/rides/{ride}/request"
        assert client.post(path,json={"stop_id":point,"start":510,"end":540}).status_code==201
        assert client.post(path,json={"stop_id":point,"start":510,"end":540}).status_code==409
        booking=client.get(API+"/trips").json()["bookings"][0]["id"]
        booking_path=API+f"/bookings/{booking}"
        assert client.get(booking_path+"/contact").json()=={"email":None}
        assert client.post(booking_path+"/status",json={"action":"accept"}).status_code==400
        login(client,driver_email,test_password)
        assert client.post(booking_path+"/status",json={"action":"accept"}).status_code==200
        login(client,rider_email,test_password)
        assert client.post(booking_path+"/status",json={"action":"confirm","agree":True}).status_code==200
        assert client.post(booking_path+"/consent",json={"share":True}).status_code==200
        assert client.get(booking_path+"/contact").json()=={"email":None}
        login(client,driver_email,test_password)
        assert client.post(booking_path+"/consent",json={"share":True}).status_code==200
        assert client.get(booking_path+"/contact").json()=={"email":rider_email}
        assert client.post(booking_path+"/messages",json={"phrase":"at_pickup"}).status_code==201
        assert client.post(booking_path+"/messages",json={"phrase":"at_pickup"}).status_code==429
        assert client.get(booking_path+"/messages").json()[0]["mine"] is True
        assert client.post(booking_path+"/consent",json={"share":False}).status_code==200
        assert client.get(booking_path+"/contact").json()=={"email":None}
        assert client.get(booking_path+"/messages").status_code==403


def test_saved_searches_are_account_scoped(db_path,make_user,test_password):
    first="saved-first@"+config.COLLEGE_EMAIL_DOMAIN
    other="saved-other@"+config.COLLEGE_EMAIL_DOMAIN
    make_user(email=first)
    make_user(email=other)
    with TestClient(create_app(db_path),headers={"Origin":ORIGIN}) as client:
        login(client,first,test_password)
        payload={"title":"Early class","day":trips.today().isoformat(),"direction":"inbound","stop_id":1,"start":510,"end":540}
        assert client.post(API+"/saved-searches",json=payload).status_code==201
        saved=client.get(API+"/saved-searches").json()
        assert saved[0]["title"]=="Early class"
        login(client,other,test_password)
        assert client.get(API+"/saved-searches").json()==[]
        assert client.delete(API+f"/saved-searches/{saved[0]['id']}").status_code==200
        login(client,first,test_password)
        assert len(client.get(API+"/saved-searches").json())==1

