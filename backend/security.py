"""
Modul Keamanan & Autentikasi FreshLog:
- Password hashing menggunakan scrypt (stdlib hashlib) dengan salt acak per pengguna
- Token JWT HS256 (RFC 7519) tanpa ketergantungan C-extension eksternal
- RBAC FastAPI dependencies (Admin vs Staf)
- Proteksi brute-force berbasis kombinasi (client_ip + username) — tanpa global DoS lock
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from typing import Any, Dict, Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.config import JWT_EXPIRE_MINUTES, JWT_SECRET, require_strict_auth

logger = logging.getLogger(__name__)

# ── Konfigurasi Brute-Force ───────────────────────────────────────────────────
MAX_ATTEMPTS = 5
LOCKOUT_DURATION = 900  # 15 menit dalam detik

# Format: {"ip::username": {"failed_attempts": int, "lockout_until": float}}
login_tracker: Dict[str, Dict[str, Any]] = {}


def _make_tracker_key(username: str, client_ip: str = "local") -> str:
    clean_user = (username or "").strip().lower()
    clean_ip = (client_ip or "local").strip().lower()
    return f"{clean_ip}::{clean_user}"


def extract_client_ip(request: Optional[Request]) -> str:
    if request is None:
        return "local"
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "local"


def check_brute_force(username: str, client_ip: str = "local") -> None:
    """Periksa status blokir brute-force untuk pasangan (client_ip, username)."""
    if not username:
        raise HTTPException(status_code=400, detail="Username tidak valid.")

    tracker_key = _make_tracker_key(username, client_ip)
    current_time = time.time()
    user_data = login_tracker.get(tracker_key)
    if not user_data:
        return

    lockout_until = float(user_data.get("lockout_until", 0.0))
    if lockout_until > current_time:
        time_left = int(lockout_until - current_time)
        minutes = time_left // 60
        seconds = time_left % 60
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Terlalu banyak percobaan login. Akses akun ini diblokir sementara "
                f"selama {minutes} menit {seconds} detik."
            ),
        )

    if lockout_until > 0 and current_time >= lockout_until:
        login_tracker[tracker_key] = {"failed_attempts": 0, "lockout_until": 0.0}


def track_failed_attempt(username: str, client_ip: str = "local") -> int:
    """Catat kegagalan login per (client_ip, username); blokir jika mencapai MAX_ATTEMPTS."""
    if not username:
        raise HTTPException(status_code=400, detail="Username tidak valid.")

    tracker_key = _make_tracker_key(username, client_ip)
    current_time = time.time()

    entry = login_tracker.get(tracker_key)
    if not entry:
        entry = {"failed_attempts": 1, "lockout_until": 0.0}
        login_tracker[tracker_key] = entry
    else:
        entry["failed_attempts"] = int(entry.get("failed_attempts", 0)) + 1

    attempts = int(entry["failed_attempts"])
    if attempts >= MAX_ATTEMPTS:
        entry["lockout_until"] = current_time + LOCKOUT_DURATION
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Akses diblokir! Anda salah memasukkan kata sandi sebanyak 5 kali. "
                "Sistem mengunci akun ini selama 15 menit untuk keamanan."
            ),
        )

    return attempts


def reset_failed_attempts(username: str, client_ip: str = "local") -> None:
    """Hapus catatan gagal login setelah autentikasi berhasil."""
    if not username:
        return
    tracker_key = _make_tracker_key(username, client_ip)
    login_tracker.pop(tracker_key, None)


# ── Password Hashing (scrypt) ─────────────────────────────────────────────────
def hash_password(password: str, salt: Optional[str] = None) -> str:
    """Menghasilkan hash scrypt berformat: scrypt$n$r$p$<salt_hex>$<hash_hex>."""
    salt_hex = salt or secrets.token_hex(16)
    n, r, p = 16384, 8, 1
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=bytes.fromhex(salt_hex),
        n=n,
        r=r,
        p=p,
        dklen=32,
    )
    return f"scrypt${n}${r}${p}${salt_hex}${derived.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verifikasi password terhadap hash scrypt (atau fallback plaintext legacy)."""
    if not plain_password or not stored_hash:
        return False

    if stored_hash.startswith("scrypt$"):
        parts = stored_hash.split("$")
        if len(parts) != 6:
            return False
        try:
            _, n_s, r_s, p_s, salt_hex, expected_hex = parts
            derived = hashlib.scrypt(
                plain_password.encode("utf-8"),
                salt=bytes.fromhex(salt_hex),
                n=int(n_s),
                r=int(r_s),
                p=int(p_s),
                dklen=32,
            )
            return hmac.compare_digest(derived.hex(), expected_hex)
        except Exception:
            return False

    # Fallback aman untuk kredensial legacy non-hash
    return hmac.compare_digest(plain_password, stored_hash)


# ── JWT HS256 (RFC 7519) ──────────────────────────────────────────────────────
def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding)


def create_access_token(
    username: str,
    role: str,
    nama: str,
    expires_minutes: int = JWT_EXPIRE_MINUTES,
) -> str:
    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": username,
        "role": role,
        "nama": nama,
        "iat": now,
        "exp": now + max(60, int(expires_minutes) * 60),
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()
    sig_b64 = _b64url_encode(signature)
    return f"{header_b64}.{payload_b64}.{sig_b64}"


def decode_access_token(token: str) -> Dict[str, Any]:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Format token tidak valid")
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise ValueError("Signature token tidak valid")

        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        exp = int(payload.get("exp", 0))
        if exp < int(time.time()):
            raise ValueError("Token sudah kedaluwarsa")
        return payload
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token autentikasi tidak valid atau kedaluwarsa: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


# ── FastAPI Dependencies (RBAC) ───────────────────────────────────────────────
_bearer_scheme = HTTPBearer(auto_error=False)


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> Optional[Dict[str, Any]]:
    if not credentials or not credentials.credentials:
        return None
    return decode_access_token(credentials.credentials)


def require_authenticated(
    user: Optional[Dict[str, Any]] = Depends(get_optional_user),
) -> Dict[str, Any]:
    """
    Memverifikasi token pengguna.
    - Jika Bearer token dikirim: selalu divalidasi (invalid -> 401).
    - Jika tidak ada token & mode production / REQUIRE_AUTH=true -> 401.
    - Jika mode demo tanpa token -> mengembalikan konteks demo agar backward-compatible.
    """
    if user is not None:
        return user
    if require_strict_auth():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autentikasi diperlukan. Silakan login terlebih dahulu.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return {"sub": "demo", "role": "admin", "nama": "Admin Demo", "is_demo_fallback": True}


def require_admin(
    user: Dict[str, Any] = Depends(require_authenticated),
) -> Dict[str, Any]:
    """Memastikan pengguna memiliki hak akses role 'admin'."""
    role = str(user.get("role", "")).strip().lower()
    if role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ditolak: Endpoint ini khusus untuk role Admin Toko.",
        )
    return user
