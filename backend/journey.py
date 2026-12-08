from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request

import config
from core import bookings, campus, consent, impact, matcher, notifications, phone, profiles, recommender, safety, trips
from core.db import database
from . import schemas as s
from .context import commuter, ctx, eligible

router = APIRouter()


def success(value=True):
    if value is False:
        raise HTTPException(409,"The action is no longer available. Refresh and try again.")
    return {"ok":True}


def search(data, app, actor, trip_id=None):
    fields = data.model_dump()
    args = [fields.pop(key) for key in ("day","direction","stop_id","start","end","vehicle_kind","helmets")]
    return bookings.discover(actor.id,*args,app.network,db_path=app.path,trip_id=trip_id,**fields)


@router.post("/rides/search")
def discover(data:s.Search,request:Request,actor=Depends(eligible)):
    return search(data,ctx(request),actor)


@router.post("/rides/{ride_id}/details")
def details(ride_id:int,data:s.Search,request:Request,actor=Depends(eligible)):
    matches = search(data.model_copy(update={"page":0}),ctx(request),actor,trip_id=ride_id)
    if not matches:
        raise HTTPException(404,"This ride is no longer available for the selected search.")
    return matches[0]


@router.post("/rides/{ride_id}/request",status_code=201)
def request_seat(ride_id:int,data:s.SeatRequest,request:Request,actor=Depends(eligible)):
    return success(bookings.request_seat(actor.id,ride_id,**data.model_dump(),db_path=ctx(request).path))


@router.post("/rides",status_code=201)
def offer(data:s.Offer,request:Request,actor=Depends(eligible)):
    information = data.model_dump()
    day, weekdays = information.pop("day"), information.pop("weekdays")
    return {"id":trips.offer(actor.id,trips.Leg(**information),day,weekdays=weekdays,db_path=ctx(request).path)}


@router.post("/rides/quote")
def quote(data:s.Leg,request:Request,actor=Depends(eligible)):
    app=ctx(request)
    vehicle=next((row for row in campus.vehicles(actor.id,db_path=app.path) if row["id"]==data.vehicle_id),None)
    profile = profiles.get_profile(actor.id, app.path)
    if not vehicle or not profile or data.seats>vehicle["passenger_capacity"]:
        raise HTTPException(400,"Choose an owned vehicle, an approved stop and valid passenger capacity.")
    with database(app.path) as conn:
        trips.validate_pickups(conn, actor.id, trips.Leg(**data.model_dump()))
    contribution, two_occupants, route=bookings.fare(
        {"kind":vehicle["kind"],"driver_zone":profile.zone_id,"seats":data.seats},app.network
    )
    return {"contribution":contribution,"two_occupants":two_occupants,"distance":route.distance_km}


@router.get("/rides/{ride_id}/edit-requests")
def edit_requests(ride_id:int,request:Request,actor=Depends(eligible)):
    return trips.edit_requests(actor.id,ride_id,ctx(request).path)


@router.put("/rides/{ride_id}")
def edit(ride_id:int,data:s.EditOffer,request:Request,actor=Depends(eligible)):
    leg = trips.Leg(**data.model_dump(exclude={"cancel_request_ids"}))
    return success(trips.edit_dated(actor.id,ride_id,leg,ctx(request).path,cancel_request_ids=data.cancel_request_ids))


@router.post("/rides/{ride_id}/cancel")
def cancel(ride_id:int,data:s.Reason,request:Request,actor=Depends(commuter)):
    return success(trips.cancel_trip(actor.id,ride_id,data.reason,ctx(request).path))


@router.post("/rides/{ride_id}/reconfirm")
def reconfirm(ride_id:int,request:Request,actor=Depends(eligible)):
    return success(trips.reconfirm(actor.id,ride_id,ctx(request).path))


@router.get("/rides/{ride_id}/groups")
def groups(ride_id:int,request:Request,actor=Depends(commuter)):
    return [{"aliases":peas,"overlap":minutes} for peas,minutes in bookings.group_options(actor.id,ride_id,ctx(request).path)]


@router.get("/trips")
def journeys(request:Request,page:int=Query(0,ge=0,le=200),actor=Depends(commuter)):
    app = ctx(request)
    rides, rows = bookings.my_journeys(actor.id,page=page,db_path=app.path)
    public_booking = ("id","trip_id","state","day","direction","trip_start","trip_end","reconfirm","kind","model",
                      "colour","stop_name","pickup_sequence","pickup_stop_count","campus_name","peer_alias",
                      "fare_paise","reason","confirm_by")
    your_bookings = []
    for row in rows:
        driver = row["driver_id"] == actor.id
        value = {key:row[key] for key in public_booking}
        if row["state"] not in {"confirmed","boarded","completed"}:
            value["model"] = value["colour"] = None
        value.update(as_driver=driver,consented=bool(row["driver_consent_at" if driver else "rider_consent_at"]),
                     phone_consented=bool(row["phone_consented"]))
        your_bookings.append(value)
    return {"rides":[dict(row) for row in rides],"bookings":your_bookings}


@router.post("/bookings/{booking_id}/status")
def status(booking_id:int,data:s.BookingAction,request:Request,actor=Depends(commuter)):
    app = ctx(request)
    if data.action in {"accept","confirm"}:
        eligible(request)
    return success(bookings.act(actor.id,booking_id,**data.model_dump(),network=app.network,db_path=app.path))


@router.get("/bookings/{booking_id}/contact")
def contact(booking_id:int,request:Request,actor=Depends(commuter)):
    return {"email":bookings.shared_contact(actor.id,booking_id,ctx(request).path)}


@router.post("/bookings/{booking_id}/consent")
def share(booking_id:int,data:s.Consent,request:Request,actor=Depends(commuter)):
    return success(bookings.consent(actor.id,booking_id,data.share,ctx(request).path))


@router.get("/bookings/{booking_id}/phone")
def shared_phone(booking_id:int,request:Request,actor=Depends(commuter)):
    return {"phone":phone.shared_phone(actor.id,booking_id,ctx(request).path)}


@router.post("/bookings/{booking_id}/phone-consent")
def share_phone(booking_id:int,data:s.Consent,request:Request,actor=Depends(commuter)):
    return success(phone.consent(actor.id,booking_id,data.share,ctx(request).path))


@router.post("/bookings/{booking_id}/boarding-code")
def board_code(booking_id:int,request:Request,actor=Depends(eligible)):
    return {"code":safety.issue_boarding(actor.id,booking_id,ctx(request).path)}


@router.post("/bookings/{booking_id}/board")
def board(booking_id:int,data:s.Code,request:Request,actor=Depends(eligible)):
    if not safety.confirm_boarding(actor.id,booking_id,data.code,ctx(request).path):
        raise HTTPException(400,"This boarding code could not be confirmed.")
    return {"ok":True}


@router.post("/bookings/{booking_id}/arrive")
def arrive(booking_id:int,request:Request,actor=Depends(commuter)):
    return {"completed":safety.arrive(actor.id,booking_id,ctx(request).path)}


@router.post("/bookings/{booking_id}/block")
def block(booking_id:int,request:Request,actor=Depends(commuter)):
    return success(safety.block_booking(actor.id,booking_id,ctx(request).path))


@router.post("/bookings/{booking_id}/report",status_code=201)
def report(booking_id:int,data:s.Report,request:Request,actor=Depends(commuter)):
    return {"id":safety.report(actor.id,booking_id,**data.model_dump(),db_path=ctx(request).path)}


@router.post("/bookings/{booking_id}/rating")
def rating(booking_id:int,data:s.Rating,request:Request,actor=Depends(commuter)):
    return success(safety.rate(actor.id,booking_id,data.score,ctx(request).path))


@router.get("/bookings/{booking_id}/settlement")
def settlement(booking_id:int,request:Request,actor=Depends(commuter)):
    row = safety.settlement_status(actor.id,booking_id,ctx(request).path)
    return dict(row) if row else None


@router.post("/bookings/{booking_id}/settlement")
def record_settlement(booking_id:int,data:s.Settlement,request:Request,actor=Depends(commuter)):
    return success(safety.settlement(actor.id,booking_id,**data.model_dump(),db_path=ctx(request).path))


@router.get("/schedule")
def schedule(request:Request,actor=Depends(commuter)):
    app=ctx(request)
    return {"templates":[dict(row) for row in trips.templates(actor.id,app.path)],
            "calendar":[dict(row) for row in trips.calendar(app.path)]}


@router.post("/schedule/{template_id}/skip")
def skip(template_id:int,data:s.Day,request:Request,actor=Depends(commuter)):
    return success(trips.skip_day(actor.id,template_id,data.day,ctx(request).path))


@router.post("/schedule/{template_id}/stop")
def stop(template_id:int,request:Request,actor=Depends(commuter)):
    return success(trips.stop_template(actor.id,template_id,ctx(request).path))


@router.post("/interest")
def interest(data:s.Interest,request:Request,actor=Depends(eligible)):
    return success(trips.record_interest(actor.id,**data.model_dump(),db_path=ctx(request).path))


@router.get("/matches")
def matches(request:Request,actor=Depends(commuter)):
    app=ctx(request)
    profile=profiles.get_profile(actor.id,app.path)
    if not profile:
        return {"recommendation":None,"matches":[]}
    rows=matcher.find_matches(actor.id,app.network,app.path,verified_only=True) if app.summary(actor)["eligible"] else []
    return {"recommendation":asdict(recommender.recommend(profile,rows,app.network)),
            "matches":[asdict(row) for row in rows if row.request_status is None][:50]}


@router.post("/matches/{peer_id}/request")
def match_request(peer_id:int,request:Request,actor=Depends(eligible)):
    app=ctx(request)
    return success(consent.send_request(actor.id,peer_id,app.path,network=app.network,verified_only=True))


@router.get("/requests")
def requests(request:Request,actor=Depends(commuter)):
    return [dict(row) for row in consent.list_requests(actor.id,ctx(request).path)]


@router.get("/requests/{request_id}/contact")
def request_contact(request_id:int,request:Request,actor=Depends(commuter)):
    return {"email":consent.get_shared_email(actor.id,request_id,ctx(request).path)}


@router.post("/requests/{request_id}/{decision}")
def decision(request_id:int,decision:str,request:Request,actor=Depends(commuter)):
    path=ctx(request).path
    if decision == "withdraw":
        return success(consent.withdraw_consent(actor.id,request_id,path))
    if decision in {"accept","decline"}:
        return success(consent.respond_to_request(actor.id,request_id,decision=="accept",path))
    raise HTTPException(404,"That request action is unavailable.")


@router.get("/notifications")
def inbox(request:Request,actor=Depends(commuter)):
    path=ctx(request).path
    pref=notifications.preferences(actor.id,path)
    return {"items":[dict(row) for row in safety.inbox(actor.id,path)],"preferences":dict(pref) if pref else None}


@router.post("/notifications/read")
def read(request:Request,actor=Depends(commuter)):
    return success(safety.mark_inbox_read(actor.id,ctx(request).path))


@router.put("/notifications/preferences")
def reminders(data:s.Reminders,request:Request,actor=Depends(commuter)):
    return success(notifications.save(actor.id,**data.model_dump(),db_path=ctx(request).path))


@router.get("/blocks")
def blocks(request:Request,actor=Depends(commuter)):
    return [{"id":row[0],"alias":row[1]} for row in safety.block_list(actor.id,ctx(request).path)]


@router.delete("/blocks/{peer_id}")
def unblock(peer_id:int,request:Request,actor=Depends(commuter)):
    return success(safety.set_block(actor.id,peer_id,False,ctx(request).path))


@router.get("/impact")
def impact_summary(request:Request,actor=Depends(commuter)):
    path=ctx(request).path
    month=impact.current_month()
    report=impact.get_monthly_impact(actor.id,month,path)
    return {"month":month,"completed":bookings.completed_counts(actor.id,path),"saved":dict(report) if report else None}


@router.post("/impact/estimate")
@router.post("/impact/report")
def estimate(data:s.Estimate,request:Request,actor=Depends(commuter)):
    app=ctx(request)
    profile=profiles.get_profile(actor.id,app.path)
    if not profile:
        raise HTTPException(400,"Save your commute profile before estimating impact.")
    distance=app.network.distance_km(profile.zone_id)
    mileage=profile.mileage_km_per_litre or config.DEFAULT_BASELINE_MILEAGE_KM_PER_LITRE
    fuel=profile.fuel_type or config.DEFAULT_BASELINE_FUEL
    low,high=impact.estimate_range(distance,mileage,fuel,data.mode,data.occupants,config.IMPACT_DETOUR_RATIO)
    if request.url.path.endswith("/report"):
        if not data.reported:
            raise HTTPException(400,"Confirm that you used this mode this month.")
        success(impact.save_monthly_impact(actor.id,impact.current_month(),high,app.path))
    return {"low":asdict(low),"high":asdict(high),"distance":distance,"fuel":fuel,"mileage":mileage,
            "fuel_price":config.FUEL_PRICE_INR_PER_LITRE[fuel],"working_days":config.WORKING_DAYS_PER_MONTH,
            "daily_trips":config.TRIPS_PER_WORKING_DAY,"emission_factor":config.CO2_KG_PER_LITRE[fuel],"detour":config.IMPACT_DETOUR_RATIO}


@router.delete("/impact/report")
def remove_report(request:Request,actor=Depends(commuter)):
    return success(impact.remove_monthly_impact(actor.id,impact.current_month(),ctx(request).path))

