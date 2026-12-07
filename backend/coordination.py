from datetime import timedelta
from core.clock import epoch as time
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field
from core import bookings, campus, security, trips
from core.db import database
from . import schemas as s
from .context import commuter, ctx

router = APIRouter()
PHRASES = {"at_pickup":"I’m at the pickup point.", "running_late":"I’m running late.", "on_the_way":"I’m on my way."}


class QuickMessage(s.Payload):
    phrase: Literal["at_pickup","running_late","on_the_way"]


class SavedSearch(s.Search):
    title: str = Field(min_length=1,max_length=40)


def check_conversation(conn, actor, booking_id):
    row,ride = bookings._check_pair(conn,actor,booking_id)
    driver,rider = ride["driver_id"],row["rider_id"]
    if (row["state"] not in {"confirmed","boarded"} or not row["driver_consent_at"] or not row["rider_consent_at"]
        or bookings.blocked(conn,driver,rider) or not security.eligible(conn,driver) or not security.eligible(conn,rider)):
        raise PermissionError("Conversation access requires an active booking and mutual consent.")
    return rider if actor == driver else driver


@router.get("/bookings/{booking_id}/messages")
def inbox(booking_id:int,request:Request,actor=Depends(commuter)):
    with database(ctx(request).path) as conn:
        conn.execute("BEGIN")
        check_conversation(conn,actor.id,booking_id)
        rows=conn.execute("SELECT * FROM web_trip_messages WHERE booking_id=? ORDER BY id DESC LIMIT 50",(booking_id,)).fetchall()
    return [{"id":row["id"],"message":PHRASES[row["phrase"]],"mine":row["author_id"]==actor.id,
             "sent_at":row["sent_at"]} for row in reversed(rows)]


@router.post("/bookings/{booking_id}/messages",status_code=201)
def send(booking_id:int,data:QuickMessage,request:Request,actor=Depends(commuter)):
    with database(ctx(request).path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        peer=check_conversation(conn,actor.id,booking_id)
        now=int(time())
        recent=conn.execute("SELECT max(sent_at),count(*) FROM web_trip_messages WHERE booking_id=? AND author_id=? AND sent_at>?",
                            (booking_id,actor.id,now-3600)).fetchone()
        if (recent[0] and now-recent[0]<10) or recent[1]>=20:
            raise HTTPException(429,"Please wait before sending another update.")
        row=conn.execute("INSERT INTO web_trip_messages (booking_id,author_id,phrase,sent_at) VALUES (?,?,?,?)",
                         (booking_id,actor.id,data.phrase,now))
        trips.notify(conn,peer,f"message:{row.lastrowid}","A commute partner sent a pickup update. Open My trips to read it.")
    return {"ok":True}


@router.get("/saved-searches")
def saved_searches(request:Request,actor=Depends(commuter)):
    with database(ctx(request).path) as conn:
        rows=conn.execute("SELECT id,title,criteria FROM web_saved_searches WHERE user_id=? ORDER BY id DESC LIMIT 10",(actor.id,)).fetchall()
    return [{"id":row["id"],"title":row["title"],"criteria":s.Search.model_validate_json(row["criteria"]).model_dump()} for row in rows]


@router.post("/saved-searches",status_code=201)
def save(data:SavedSearch,request:Request,actor=Depends(commuter)):
    title=campus.text_field(data.title,"Search name",40)
    criteria=s.Search.model_validate(data.model_dump(exclude={"title"})).model_copy(update={"page":0})
    with database(ctx(request).path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        count=conn.execute("SELECT count(*) FROM web_saved_searches WHERE user_id=? AND title<>?",(actor.id,title)).fetchone()[0]
        if count>=10:
            raise HTTPException(409,"Remove a saved search before saving another.")
        conn.execute("""INSERT INTO web_saved_searches (user_id,title,criteria) VALUES (?,?,?)
                        ON CONFLICT(user_id,title) DO UPDATE SET criteria=excluded.criteria""",
                     (actor.id,title,criteria.model_dump_json()))
    return {"ok":True}


@router.delete("/saved-searches/{search_id}")
def remove(search_id:int,request:Request,actor=Depends(commuter)):
    with database(ctx(request).path) as conn:
        conn.execute("DELETE FROM web_saved_searches WHERE id=? AND user_id=?",(search_id,actor.id))
    return {"ok":True}

