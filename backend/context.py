from dataclasses import dataclass
from pathlib import Path
from secrets import compare_digest, token_urlsafe
from hashlib import sha256
from hmac import digest
from core.clock import epoch as time

from fastapi import HTTPException, Request, Response
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL

from core import auth, security
from core.db import database
from core.zones import CommuteNetwork

COOKIE = "bmsmiles_session"
LIFETIME = 12 * 3600


def token_hash(token):
    return sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class Member:
    id: int
    role: str
    token: str


class Context:
    def __init__(self, path: Path, network: CommuteNetwork, *, secure, origins, key):
        self.path = path
        self.network = network
        self.secure = secure
        self.origins = origins
        self.key = key
        self.engine = create_engine(URL.create("sqlite", database=str(path)), connect_args={"timeout":10})
        @event.listens_for(self.engine, "connect")
        def foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

    def csrf(self, token):
        return digest(self.key, token.encode(), "sha256").hex()

    def actor(self, token):
        if not token or len(token) > 100:
            return None
        with self.engine.connect() as conn:
            row = conn.execute(text("""
                SELECT u.id,u.account_role FROM web_sessions w
                JOIN users u ON u.id=w.user_id LEFT JOIN account_security s ON s.user_id=u.id
                WHERE w.token_hash=:token AND w.expires>:now
                  AND w.epoch=coalesce(s.session_epoch,0) AND coalesce(s.inactive,0)=0
            """), {"token":token_hash(token),"now":int(time())}).first()
        return Member(row[0],row[1],token) if row else None

    def create_session(self, user_id, previous, response):
        epoch = security.session_epoch(user_id,self.path)
        if epoch is None:
            raise HTTPException(401, "This account is unavailable.")
        token = token_urlsafe(32)
        with self.engine.begin() as conn:
            conn.execute(text("DELETE FROM web_sessions WHERE expires<=:now OR token_hash=:old"),
                         {"now":int(time()),"old":token_hash(previous or "")})
            conn.execute(text("INSERT INTO web_sessions VALUES (:token,:uid,:epoch,:expiry)"),
                         {"token":token_hash(token),"uid":user_id,"epoch":epoch,"expiry":int(time())+LIFETIME})
        response.set_cookie(COOKIE,token,max_age=LIFETIME,httponly=True,secure=self.secure,samesite="lax",path="/")
        return self.summary(Member(user_id,auth.account_role(user_id,self.path),token))

    def logout(self, actor, response):
        with self.engine.begin() as conn:
            conn.execute(text("DELETE FROM web_sessions WHERE token_hash=:token"), {"token":token_hash(actor.token)})
        response.delete_cookie(COOKIE,httponly=True,secure=self.secure,samesite="lax")

    def summary(self, actor):
        with database(self.path) as conn:
            profile = conn.execute("SELECT alias FROM profiles WHERE user_id=?",(actor.id,)).fetchone()
            preferences = conn.execute("SELECT 1 FROM commuter_preferences WHERE user_id=?", (actor.id,)).fetchone()
            moderator = conn.execute("SELECT 1 FROM moderators WHERE user_id=?",(actor.id,)).fetchone()
            phone_on_file = conn.execute("SELECT 1 FROM contact_details WHERE user_id=? AND phone IS NOT NULL",(actor.id,)).fetchone()
            return {"role":actor.role,"alias":profile[0] if profile else None,
                    "eligible":security.eligible(conn,actor.id),
                    "commute_configured":bool(profile and preferences),
                    "phone_on_file":bool(phone_on_file),
                    "moderator":bool(moderator and actor.role=="admin"),
                    "csrf":self.csrf(actor.token)}


def ctx(request: Request) -> Context:
    return request.app.state.context


def member(request: Request) -> Member:
    actor = ctx(request).actor(request.cookies.get(COOKIE))
    if not actor:
        raise HTTPException(401,"Sign in to continue.")
    if request.method not in {"GET","HEAD","OPTIONS"}:
        if not compare_digest(ctx(request).csrf(actor.token),request.headers.get("x-csrf-token","")):
            raise HTTPException(403,"Refresh the page before trying again.")
    return actor


def commuter(request: Request) -> Member:
    actor = member(request)
    if actor.role != "commuter":
        raise HTTPException(403,"A commuter account is required.")
    return actor


def eligible(request: Request) -> Member:
    actor = commuter(request)
    if not ctx(request).summary(actor)["eligible"]:
        raise HTTPException(403,"Finish your commute profile and make sure ride booking is enabled.")
    return actor


def admin(request: Request) -> Member:
    actor = member(request)
    with database(ctx(request).path) as conn:
        security.require_admin(conn,actor.id)
    return actor

