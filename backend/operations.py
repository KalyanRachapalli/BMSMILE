from dataclasses import asdict

from fastapi import APIRouter, Depends, Request
from core import admin as analytics, campus, safety, trips
from . import schemas as s
from .context import admin, ctx
from .journey import success

router = APIRouter(prefix="/admin")


@router.get("/demand")
def demand(request:Request,actor=Depends(admin)):
    app=ctx(request)
    result=asdict(analytics.published_dashboard(analytics.load_dashboard(actor.id,app.network,app.path)))
    result.pop("cells")
    result["impact"].pop("adoption_rate")
    queue,offers=analytics.mobility_signals(actor.id,app.path)
    return {**result,"interest":[{"zone":r[0],"direction":r[1],"start":r[2],"count":r[3]} for r in queue],
            "open_offers":offers}


@router.get("/stops")
def stops(request:Request,actor=Depends(admin)):
    return [dict(row) for row in campus.stops(ctx(request).path,admin_id=actor.id)]


@router.post("/stops",status_code=201)
def add_stop(data:s.Stop,request:Request,actor=Depends(admin)):
    return {"id":campus.save_stop(actor.id,**data.model_dump(),db_path=ctx(request).path)}


@router.put("/stops/{stop_id}")
def toggle_stop(stop_id:int,data:s.Toggle,request:Request,actor=Depends(admin)):
    return success(campus.set_stop_active(actor.id,stop_id,data.active,ctx(request).path))


@router.post("/stops/merge")
def merge_stops(data:s.StopMerge,request:Request,actor=Depends(admin)):
    return success(campus.merge_stops(actor.id,data.source_id,data.target_id,ctx(request).path))


@router.post("/roster/preview")
def preview(data:s.CSV,_=Depends(admin)):
    rows=campus.roster_preview(data.content)
    return {"count":len(rows),"categories":{name:sum(row[2]==name for row in rows) for name in sorted(campus.CATEGORIES)}}


@router.post("/roster")
def roster(data:s.CSV,request:Request,actor=Depends(admin)):
    return {"count":campus.import_roster(actor.id,data.content,ctx(request).path)}


@router.get("/vehicles")
def vehicles(request:Request,actor=Depends(admin)):
    return [dict(row) for row in campus.vehicles(actor.id,review=True,db_path=ctx(request).path)]


@router.put("/vehicles/{vehicle_id}")
def review(vehicle_id:int,data:s.Review,request:Request,actor=Depends(admin)):
    return success(campus.review_vehicle(actor.id,vehicle_id,**data.model_dump(),db_path=ctx(request).path))


@router.get("/calendar")
def calendar(request:Request,_=Depends(admin)):
    return [dict(row) for row in trips.calendar(ctx(request).path)]


@router.put("/calendar")
def update_calendar(data:s.Calendar,request:Request,actor=Depends(admin)):
    return success(trips.set_calendar(actor.id,**data.model_dump(),db_path=ctx(request).path))


@router.get("/pilots")
def pilots(request:Request,actor=Depends(admin)):
    return [dict(row) for row in analytics.pilot_corridors(actor.id,ctx(request).path)]


@router.put("/pilots/{corridor_id}")
def pilot(corridor_id:str,data:s.Toggle,request:Request,actor=Depends(admin)):
    return success(analytics.set_pilot(actor.id,corridor_id,data.active,ctx(request).path))


@router.get("/reports")
def reports(request:Request,actor=Depends(admin)):
    return [dict(row) for row in safety.report_queue(actor.id,ctx(request).path)]


@router.put("/reports/{report_id}")
def review_report(report_id:int,data:s.Moderation,request:Request,actor=Depends(admin)):
    return success(safety.moderate(actor.id,report_id,**data.model_dump(),db_path=ctx(request).path))

