"""
Konfigurasi terpusat aplikasi FreshLog.
Memuat variabel lingkungan dari .env (jika ada) tanpa menimpa env sistem.
"""

from __future__ import annotations

import logging
import os
import secrets
from pathlib import Path
from typing import List

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"


def _load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    try:
        with env_path.open("r", encoding="utf-8") as fh:
            for raw_line in fh:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key:
                    os.environ.setdefault(key, val)
    except OSError as exc:
        logging.warning("Gagal membaca .env: %s", exc)


_load_dotenv(ENV_FILE)


def get_app_env() -> str:
    """Mengembalikan mode aplikasi: 'demo' atau 'production'."""
    return os.getenv("APP_ENV", "demo").strip().lower()


def is_production() -> bool:
    return get_app_env() == "production"


def require_strict_auth() -> bool:
    """True jika semua endpoint terproteksi wajib membawa Bearer JWT valid."""
    flag = os.getenv("REQUIRE_AUTH", "").strip().lower()
    if flag in {"1", "true", "yes"}:
        return True
    if flag in {"0", "false", "no"}:
        return False
    return is_production()


def get_cors_origins() -> List[str]:
    raw = os.getenv("CORS_ORIGINS", "").strip()
    if raw:
        origins = [o.strip() for o in raw.split(",") if o.strip()]
        if origins:
            return origins
    if is_production():
        return [
            "https://inventori-api-production.up.railway.app",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ]
    return [
        "https://inventori-api-production.up.railway.app",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
        "http://localhost:3000",
        "null",
    ]


def configure_logging() -> None:
    default_level = "INFO" if is_production() else "INFO"
    level_name = os.getenv("LOG_LEVEL", default_level).strip().upper()
    level = getattr(logging, level_name, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


# ── Kredensial & Integrasi ────────────────────────────────────────────────────
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest").strip()
GEMINI_FALLBACK_MODELS: List[str] = [
    m.strip()
    for m in os.getenv(
        "GEMINI_FALLBACK_MODELS",
        "gemini-flash-lite-latest,gemini-flash-latest,gemini-2.5-flash",
    ).split(",")
    if m.strip()
]

TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_AUTO_CHAT_ID: str = os.getenv("TELEGRAM_AUTO_CHAT_ID", "").strip()
TELEGRAM_DAILY_HOUR_WIB: int = int(os.getenv("TELEGRAM_DAILY_HOUR_WIB", "7"))
TELEGRAM_SCHEDULER_ENABLED: bool = (
    os.getenv("TELEGRAM_SCHEDULER_ENABLED", "true").strip().lower()
    in {"1", "true", "yes"}
)

# Supabase REST Configuration (opsional; fallback otomatis ke JSON lokal jika kosong)
SUPABASE_URL: str = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_KEY: str = (
    os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    or os.getenv("SUPABASE_KEY", "").strip()
)

# JWT Configuration (ephemeral secure secret jika tidak disetel di env)
_DEFAULT_DEV_SECRET = "freshlog-dev-secret-change-in-production-2026"
JWT_SECRET: str = os.getenv("JWT_SECRET", "").strip() or (
    secrets.token_urlsafe(48) if is_production() else _DEFAULT_DEV_SECRET
)
JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))

# Direktori data lokal
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
FRONTEND_DIR = BASE_DIR / "frontend"
