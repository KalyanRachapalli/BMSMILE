from contextlib import asynccontextmanager
import asyncio
import logging
import os
import re
from pathlib import Path
from secrets import token_bytes
import sqlite3

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import config
from core import bookings, campus, mail, notifications, security, trips
from core.db import database, initialize_database
from core.zones import CommuteNetwork
from . import accounts, coordination, journey, operations
from .context import COOKIE, Context

ROOT = Path(__file__).resolve().parents[1]
LOG = logging.getLogger(__name__)


def create_app(path=None, assets=None):
    path = Path(path or os.environ.get("MOBILITY_DB_PATH",ROOT/"data"/"bmsmiles-web.db"))
    assets = Path(assets or ROOT/"frontend"/"dist").resolve()
    origins = set(os.environ.get("BMSMILES_ORIGINS",
        "http://localhost:8501,http://127.0.0.1:8501,http://localhost:5173,http://127.0.0.1:5173").split(","))
    secure = os.environ.get("BMSMILES_ENV") == "production"
    session_secret = os.environ.get("BMSMILES_SESSION_SECRET","").encode()

    @asynccontextmanager
    async def life(app):
        if secure and config.DEMO_MODE:
            raise RuntimeError("Production startup refused: BMSMILES_DEMO must be disabled.")
        if secure and len(session_secret)<32:
            raise RuntimeError("Set a production session secret of at least 32 bytes.")
        if secure and len(os.environ.get("BMSMILES_SECRET", "").encode())<32:
            raise RuntimeError("Set BMSMILES_SECRET to at least 32 bytes in production.")
        network = CommuteNetwork.from_config(*initialize_database(path))
        with database(path) as conn:
            synthetic = security.is_synthetic(conn)
        if secure and synthetic:
            raise RuntimeError("Production startup refused: the selected database is marked synthetic.")
        LOG.info("BMSMiles mode=%s dataset=%s", "production" if secure else "development",
                 "synthetic" if synthetic else "institutional")
        app.state.context = Context(path,network,secure=secure,origins=origins,key=session_secret or token_bytes(32))
        async def maintain():
            while True:
                try:
                    await asyncio.to_thread(trips.materialize,path)
                    await asyncio.to_thread(bookings.expire,path)
                    await asyncio.to_thread(notifications.maybe_remind,db_path=path)
                except (sqlite3.Error, ValueError):
                    LOG.warning("Scheduled journey maintenance could not complete.")
                await asyncio.sleep(60)
        async def send_mail():
            while True:
                try:
                    await asyncio.to_thread(mail.deliver_due,path)
                except sqlite3.Error:
                    LOG.warning("Could not process the ride email queue.")
                await asyncio.sleep(30)
        tasks = [asyncio.create_task(maintain())]
        if security.smtp_configured():
            tasks.append(asyncio.create_task(send_mail()))
        else:
            LOG.info("SMTP is not configured. Ride emails are disabled.")
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            app.state.context.engine.dispose()

    app = FastAPI(title="BMSMiles",version="1.0",docs_url="/api/docs",openapi_url="/api/openapi.json",redoc_url=None,lifespan=life)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        api = request.url.path.startswith("/api/")
        if api and request.method not in {"GET","HEAD","OPTIONS"} and request.headers.get("origin") not in origins:
            return JSONResponse({"detail":"This request must come from BMSMiles."},status_code=403,headers={"Cache-Control":"no-store"})
        response = await call_next(request)
        if api:
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if request.url.path not in {"/api/docs","/api/docs/oauth2-redirect"}:
            response.headers["Content-Security-Policy"] = ("default-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
                "form-action 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: https://tile.openstreetmap.org; connect-src 'self'")
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_, error):
        fields = [str(item["loc"][-1]) for item in error.errors()]
        return JSONResponse({"detail":"Check the required fields and try again.","fields":fields},status_code=422)

    @app.exception_handler(ValueError)
    async def bad_value(_, error):
        return JSONResponse({"detail":str(error)},status_code=400)

    @app.exception_handler(PermissionError)
    async def forbidden(_, error):
        return JSONResponse({"detail":str(error)},status_code=403)

    @app.exception_handler(sqlite3.Error)
    async def storage_error(_, error):
        LOG.warning("SQLite operation failed (%s).",type(error).__name__)
        return JSONResponse({"detail":"Storage is temporarily unavailable. Please try again."},status_code=503)

    for router in (accounts.router,journey.router,operations.router,coordination.router):
        app.include_router(router,prefix="/api/v1")

    @app.get("/api/health")
    def health(request: Request):
        with database(request.app.state.context.path) as conn:
            conn.execute("SELECT 1").fetchone()
        return {"status":"ok"}

    @app.get("/api/v1/network")
    def public_network(request: Request):
        context = request.app.state.context
        viewer = context.actor(request.cookies.get(COOKIE))
        with database(context.path) as conn:
            synthetic = security.is_synthetic(conn)
        security_phone=config.CAMPUS_SECURITY_PHONE
        if not re.fullmatch(r"\+?[0-9][0-9 ()-]{7,19}",security_phone):
            security_phone=None
        transport_email=config.TRANSPORT_OFFICE_EMAIL
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",transport_email):
            transport_email=None
        return {"zones":list(context.network.zones.values()),"campus":context.network.campus,
                "corridors":context.network.corridors,"today":trips.today(),"domain":config.COLLEGE_EMAIL_DOMAIN,
                "demo":synthetic,"demo_codes":synthetic and config.DEMO_MODE,"real_enabled":config.REAL_TRIPS_ENABLED,
                "smtp":security.smtp_configured(),"settlement":config.PAYMENT_RECORDING_ENABLED,
                "safety_contacts":{"india_emergency_phone":"112","campus_security_phone":security_phone,
                                   "transport_office_email":transport_email},
                "stops":[dict(row) for row in campus.stops(context.path, include_community=viewer is not None)]}

    if (assets/"assets").is_dir():
        app.mount("/assets",StaticFiles(directory=assets/"assets"),name="assets")

    @app.get("/{path:path}",include_in_schema=False)
    def frontend(path: str):
        if path == "api" or path.startswith("api/"):
            return JSONResponse({"detail":"Endpoint unavailable."},status_code=404)
        candidate = (assets/path).resolve()
        if candidate.is_relative_to(assets) and candidate.is_file():
            return FileResponse(candidate)
        if (assets/"index.html").is_file():
            return FileResponse(assets/"index.html",headers={"Cache-Control":"no-cache"})
        return JSONResponse({"detail":"Build the React frontend or open the Vite development server."},status_code=503)

    return app


app = create_app()

