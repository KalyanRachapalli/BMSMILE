from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request, Response
import config
from core import auth, campus, phone, profiles, security
from core.db import database
from . import schemas as s
from .context import COOKIE, commuter, ctx, member

router = APIRouter()


@router.get("/auth/session")
def session(request: Request):
    app = ctx(request)
    actor = app.actor(request.cookies.get(COOKIE))
    return app.summary(actor) if actor else None


@router.post("/auth/login")
def login(data: s.Login, request: Request, response: Response):
    app = ctx(request)
    uid = auth.authenticate(data.email,data.password.get_secret_value(),app.path)
    if uid is None:
        raise HTTPException(401,"Check your college email and password. After several attempts, wait five minutes.")
    return app.create_session(uid,request.cookies.get(COOKIE),response)


@router.post("/auth/register", status_code=201)
def register(data: s.Register, request: Request, response: Response):
    app = ctx(request)
    uid = auth.register_commuter(data.email,data.password.get_secret_value(),data.consent,app.path,phone=data.phone)
    return app.create_session(uid,request.cookies.get(COOKIE),response)


@router.post("/auth/logout")
def logout(request: Request,response: Response,actor=Depends(member)):
    ctx(request).logout(actor,response)
    return {"ok":True}


@router.post("/auth/recovery")
def recovery(data: s.Email, request: Request):
    app = ctx(request)
    if not security.smtp_configured():
        raise HTTPException(503,"Email recovery is unavailable on this installation.")
    uid = security.recovery_user(data.email,app.path)
    if uid:
        try:
            security.issue(uid,"smtp",purpose="recovery",db_path=app.path)
        except ValueError:
            pass
    return {"message":"If the address is eligible, check its inbox for a recovery code."}


@router.post("/auth/reset")
def reset(data: s.Recovery, request: Request):
    app = ctx(request)
    if not security.smtp_configured():
        raise HTTPException(503,"Email recovery is unavailable on this installation.")
    uid = security.recovery_user(data.email,app.path)
    if not uid or not security.redeem(uid,data.code,new_password=data.password.get_secret_value(),db_path=app.path):
        raise HTTPException(400,"The recovery code could not be accepted.")
    return {"ok":True}


@router.get("/profile")
def get_profile(request: Request,actor=Depends(commuter)):
    app = ctx(request)
    profile = profiles.get_profile(actor.id,app.path)
    pref = campus.preferences(actor.id,app.path)
    return {"profile":asdict(profile) if profile else None,"preferences":dict(pref) if pref else None}


@router.put("/profile")
def save_profile(data: s.Profile,request: Request,actor=Depends(commuter)):
    profiles.save_profile(actor.id,profiles.CommuteProfile(**data.model_dump()),ctx(request).path)
    return {"ok":True}


@router.get("/profile/phone")
def get_phone(request:Request,actor=Depends(commuter)):
    return phone.own_phone(actor.id,ctx(request).path)


@router.put("/profile/phone")
def save_phone(data:s.Phone,request:Request,actor=Depends(commuter)):
    return phone.save_phone(actor.id,data.phone,ctx(request).path)


@router.put("/profile/preferences")
def preferences(data: s.Preferences,request: Request,actor=Depends(commuter)):
    with database(ctx(request).path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        changes = data.model_dump()
        previous = conn.execute(
            "SELECT preferred_campus_id FROM commuter_preferences WHERE user_id=?", (actor.id,)
        ).fetchone()
        if previous:
            for field in previous.keys():
                if field not in data.model_fields_set:
                    changes[field] = previous[field]
        campus.save_preferences(actor.id, **changes, connection=conn)
    return {"ok":True}


@router.put("/profile/setup")
def complete_setup(data: s.CommuteSetup, request: Request, actor=Depends(commuter)):
    with database(ctx(request).path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        record = campus.commuter(conn, actor.id)
        auth.normalize_email(record["college_email"])
        saved = profiles.read_profile(conn, actor.id)
        category = record["category"] if record["roster_active"] else None
        campus_role = (
            ("student" if category == "student" else "staff") if category
            else saved.campus_role if saved else "student"
        )
        profile = profiles.CommuteProfile(
            alias=saved.alias if saved else "Campus commuter",
            campus_role=campus_role,
            **data.profile.model_dump(),
        )
        profiles.save_profile(actor.id, profile, connection=conn)
        campus.save_preferences(actor.id, **data.preferences.model_dump(), connection=conn)
    return {"ok":True}


@router.post("/pickup-stops", status_code=201)
def add_pickup_stop(data: s.PickupStop, request: Request, actor=Depends(commuter)):
    with database(ctx(request).path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        stop_id = campus.add_commuter_stop(conn, actor.id, data.name, data.zone_id)
    return {"id":stop_id}


@router.post("/pickup-stops/suggestions")
def pickup_stop_suggestions(data:s.StopCheck,request:Request,actor=Depends(commuter)):
    return campus.stop_suggestions(actor.id,data.name,data.zone_id,lat=data.lat,lon=data.lon,db_path=ctx(request).path)


@router.post("/profile/password")
def password(data:s.Password,request:Request,response:Response,actor=Depends(commuter)):
    app=ctx(request)
    if not data.new_password or not security.change_account(actor.id,data.password.get_secret_value(),
                new_password=data.new_password.get_secret_value(),db_path=app.path):
        raise HTTPException(400,"The current password could not be confirmed.")
    app.logout(actor,response)
    return {"ok":True}


@router.post("/profile/deactivate")
def deactivate(data:s.Password,request:Request,response:Response,actor=Depends(commuter)):
    app=ctx(request)
    if not security.change_account(actor.id,data.password.get_secret_value(),deactivate=True,db_path=app.path):
        raise HTTPException(400,"The current password could not be confirmed.")
    app.logout(actor,response)
    return {"ok":True}


@router.post("/profile/delete")
def delete(data:s.Password,request:Request,response:Response,actor=Depends(commuter)):
    app=ctx(request)
    if not auth.delete_commuter(actor.id,data.password.get_secret_value(),app.path):
        raise HTTPException(400,"The current password could not be confirmed.")
    app.logout(actor,response)
    return {"ok":True}


@router.get("/vehicles")
def vehicles(request: Request,actor=Depends(commuter)):
    fields=("id","model","kind","colour","passenger_capacity","active")
    return [{key:row[key] for key in fields} for row in campus.vehicles(actor.id,db_path=ctx(request).path)]


@router.post("/vehicles",status_code=201)
def vehicle(data:s.Vehicle,request:Request,actor=Depends(commuter)):
    return {"id":campus.add_vehicle(actor.id,**data.model_dump(),db_path=ctx(request).path)}

