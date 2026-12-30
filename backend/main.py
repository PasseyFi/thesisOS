"""FastAPI application: CORS, route registration, SPA hosting, and Observables agent scheduler."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from backend.auth import hosted_auth_middleware
from backend.config import ROOT_DIR, cors_origins, hosted_mode, scheduler_disabled, storage_backend
from backend.llm import QuotaExhausted
from backend.routes import aggregation, agents, chat, copilot, inbox, me, portfolio, public, routines, settings, theses, workspaces
from backend.scheduler import start_scheduler, stop_scheduler
from backend.showcase import seed_showcase_data
from backend.storage import ensure_layout, load_routines_file

FRONTEND_DIST: Path = ROOT_DIR / "frontend" / "dist"
BACKEND_STATIC: Path = ROOT_DIR / "backend" / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    if storage_backend() == "pocketbase":
        from backend.pb_bootstrap import bootstrap_pocketbase

        bootstrap_pocketbase()
    ensure_layout()
    load_routines_file()
    if hosted_mode() and storage_backend() != "pocketbase":
        seed_showcase_data()
    if not scheduler_disabled():
        start_scheduler()
    try:
        yield
    finally:
        await stop_scheduler()


app = FastAPI(title="ThesisOS", version="0.4.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(BaseHTTPMiddleware, dispatch=hosted_auth_middleware)


@app.exception_handler(QuotaExhausted)
async def quota_exhausted_handler(_request, _exc: QuotaExhausted) -> JSONResponse:
    return JSONResponse(
        status_code=402,
        content={"error": QuotaExhausted.error, "message": QuotaExhausted.message},
    )


app.include_router(inbox.router)
app.include_router(aggregation.router)
app.include_router(theses.router)
app.include_router(chat.router)
app.include_router(copilot.router)
app.include_router(portfolio.router)
app.include_router(settings.router)
app.include_router(routines.router)
app.include_router(me.router)
app.include_router(public.router)
app.include_router(workspaces.router)
app.include_router(agents.router)

if BACKEND_STATIC.is_dir():
    app.mount("/static", StaticFiles(directory=BACKEND_STATIC), name="backend-static")

if FRONTEND_DIST.is_dir() and (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{full_path:path}")
def spa_fallback(full_path: str):
    if (
        full_path == "api"
        or full_path.startswith("api/")
        or full_path == "static"
        or full_path.startswith("static/")
        or full_path in {"docs", "redoc", "openapi.json"}
    ):
        raise HTTPException(status_code=404, detail="Not Found")
    if not FRONTEND_DIST.is_dir():
        raise HTTPException(status_code=404, detail="Not Found")
    candidate = FRONTEND_DIST / full_path
    if full_path and candidate.is_file():
        return FileResponse(candidate)
    index = FRONTEND_DIST / "index.html"
    if not index.is_file():
        raise HTTPException(status_code=404, detail="Not Found")
    return FileResponse(index)
