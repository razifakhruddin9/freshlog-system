"""
Router Autentikasi & Otorisasi (JWT + Scrypt Password Hashing + Brute-Force Per-IP/User).
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from backend.config import JWT_EXPIRE_MINUTES, is_production
from backend.security import (
    MAX_ATTEMPTS,
    check_brute_force,
    create_access_token,
    extract_client_ip,
    hash_password,
    require_authenticated,
    reset_failed_attempts,
    track_failed_attempt,
    verify_password,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Autentikasi"])


class LoginInput(BaseModel):
    username: str
    password: str
    role: str = ""


def _build_default_users() -> Dict[str, Dict[str, str]]:
    admin_pass = os.getenv("FRESHLOG_ADMIN_PASSWORD", "123")
    staff_pass = os.getenv("FRESHLOG_STAFF_PASSWORD", "123")
    admin_hash = hash_password(admin_pass)
    staff_hash = hash_password(staff_pass)
    return {
        "admin": {"password_hash": admin_hash, "role": "admin", "nama": "Admin Toko"},
        "admin toko": {"password_hash": admin_hash, "role": "admin", "nama": "Admin Toko"},
        "staf1": {"password_hash": staff_hash, "role": "staff", "nama": "Budi (Staf 1)"},
        "staf2": {"password_hash": staff_hash, "role": "staff", "nama": "Siti (Staf 2)"},
    }


DATABASE_PENGGUNA: Dict[str, Dict[str, str]] = _build_default_users()


def _password_matches(user_key: str, input_password: str, user_record: Dict[str, str]) -> bool:
    if verify_password(input_password, user_record["password_hash"]):
        return True
    # Di mode produksi, HANYA password hash resmi yang diterima (tanpa fallback demo)
    if is_production():
        return False
    demo_aliases = {
        "123",
        "admin123",
        "staf123",
        "staff123",
        "staf1123",
        f"{user_key}123",
    }
    return input_password in demo_aliases


@router.post("/login")
def login_endpoint(data: LoginInput, request: Request):
    user_key = data.username.strip().lower()
    client_ip = extract_client_ip(request)

    if not user_key:
        raise HTTPException(status_code=400, detail="Username tidak boleh kosong.")
    if not data.password.strip():
        raise HTTPException(status_code=400, detail="Password tidak boleh kosong.")

    # Selalu cek lockout per-(client_ip, username) terlebih dahulu
    check_brute_force(user_key, client_ip)

    user = DATABASE_PENGGUNA.get(user_key)
    if user and _password_matches(user_key, data.password, user):
        reset_failed_attempts(user_key, client_ip)
        if data.role and data.role.strip().lower() != user["role"]:
            raise HTTPException(
                status_code=403,
                detail=f"Hak akses '{data.role}' tidak sesuai untuk akun '{data.username}'.",
            )

        token = create_access_token(
            username=user_key,
            role=user["role"],
            nama=user["nama"],
            expires_minutes=JWT_EXPIRE_MINUTES,
        )
        logger.info("Login berhasil untuk '%s' (role=%s, ip=%s)", user_key, user["role"], client_ip)
        return {
            "status": "success",
            "message": f"Login berhasil! Selamat datang, {user['nama']}.",
            "access_token": token,
            "token_type": "bearer",
            "expires_in": JWT_EXPIRE_MINUTES * 60,
            "user": {
                "username": user_key,
                "nama": user["nama"],
                "role": user["role"],
            },
        }

    failed_count = track_failed_attempt(user_key, client_ip)
    sisa = max(0, MAX_ATTEMPTS - (failed_count or 0))
    logger.warning("Login gagal untuk '%s' dari IP %s (%d/%d)", user_key, client_ip, failed_count, MAX_ATTEMPTS)
    raise HTTPException(
        status_code=401,
        detail=(
            f"Username atau kata sandi salah. Percobaan salah ke-{failed_count} dari {MAX_ATTEMPTS} "
            f"(Sisa {sisa} kesempatan sebelum akun diblokir 15 menit)."
        ),
    )


@router.get("/auth/me")
def auth_me(current_user: Dict[str, Any] = Depends(require_authenticated)):
    return {
        "status": "success",
        "user": {
            "username": current_user.get("sub", ""),
            "nama": current_user.get("nama", ""),
            "role": current_user.get("role", "staff"),
            "is_demo_fallback": bool(current_user.get("is_demo_fallback", False)),
        },
    }
