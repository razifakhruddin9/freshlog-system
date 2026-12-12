"""
FreshLog FastAPI Entrypoint — Arsitektur Modular (Routers + Security + Scheduler + SPA Static).
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from backend.config import (
    FRONTEND_DIR,
    configure_logging,
    get_app_env,
    get_cors_origins,
)
from backend.routers import ai, auth, inventory, notifications
from backend.scheduler import start_scheduler, stop_scheduler
from backend.timezone_utils import iso_now_wib

configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    start_scheduler()
    try:
        yield
    finally:
        await stop_scheduler()


app = FastAPI(
    title="API Inventori Pintar UMKM — FreshLog",
    description="Backend modular FEFO, Analitik Risiko, Preskripsi AI Gemini, & Dampak Penyelamatan Pangan.",
    version="2.0.0",
    lifespan=lifespan,
)

# ── CORS Middleware (terkendali via CORS_ORIGINS) ─────────────────────────────
allowed_origins = get_cors_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials="*" not in allowed_origins,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
)

# ── Registrasi Modular Routers ────────────────────────────────────────────────
app.include_router(auth.router)
app.include_router(inventory.router)
app.include_router(ai.router)
app.include_router(notifications.router)


# ── Health Check & Canonical Frontend Entrypoint ──────────────────────────────
@app.get("/api/health", tags=["Sistem"])
@app.get("/health", tags=["Sistem"])
def api_health():
    return {
        "status": "API berjalan",
        "versi": "2.0.0",
        "env": get_app_env(),
        "waktu_wib": iso_now_wib(),
    }


@app.get("/Freshlog.html", include_in_schema=False)
def legacy_freshlog_redirect():
    """Redirect permanen dari URL lama Freshlog.html ke entrypoint tunggal /."""
    return RedirectResponse(url="/", status_code=301)


@app.get("/", include_in_schema=False)
def root():
    index_html = FRONTEND_DIR / "index.html"
    if index_html.exists():
        return FileResponse(index_html)
    return {"status": "API berjalan", "versi": "2.0.0"}


# ── Mount Frontend Static Assets (SPA + PWA manifest & sw.js) ─────────────────
if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
