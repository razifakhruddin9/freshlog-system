"""
Router Notifikasi Bot Telegram & Jadwal Peringatan Harian FEFO (WIB).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.bot import kirim_pesan_telegram_async
from backend.scheduler import (
    get_scheduler_config,
    jalankan_pengiriman_ringkasan_harian,
    update_scheduler_config,
)
from backend.security import require_admin, require_authenticated
from backend.timezone_utils import iso_now_wib

router = APIRouter(tags=["Notifikasi & Scheduler"])


class NotifikasiRequest(BaseModel):
    chat_id: str
    pesan: str


class JadwalNotifikasiInput(BaseModel):
    enabled: bool = True
    chat_id: str = ""
    hour_wib: int = Field(default=7, ge=0, le=23)


class TriggerRingkasanInput(BaseModel):
    chat_id: Optional[str] = None
    batches: Optional[List[Dict[str, Any]]] = None


@router.post("/kirim-notifikasi")
async def api_kirim_notifikasi(
    data: NotifikasiRequest,
    _admin: Dict[str, Any] = Depends(require_admin),
):
    if not data.chat_id.strip():
        raise HTTPException(status_code=400, detail="Chat ID wajib diisi")

    hasil = await kirim_pesan_telegram_async(data.chat_id, data.pesan)
    if hasil.get("ok"):
        return {"status": "success", "message": "Notifikasi Telegram berhasil terkirim!"}
    raise HTTPException(status_code=400, detail=hasil.get("description", "Gagal mengirim pesan"))


@router.get("/notifikasi/jadwal")
def api_get_jadwal_notifikasi(
    _user: Dict[str, Any] = Depends(require_authenticated),
):
    cfg = get_scheduler_config()
    return {
        "status": "success",
        "server_time_wib": iso_now_wib(),
        "jadwal": cfg,
    }


@router.post("/notifikasi/jadwal")
def api_simpan_jadwal_notifikasi(
    data: JadwalNotifikasiInput,
    _admin: Dict[str, Any] = Depends(require_admin),
):
    updated = update_scheduler_config(
        enabled=data.enabled,
        chat_id=data.chat_id,
        hour_wib=data.hour_wib,
    )
    return {
        "status": "success",
        "message": (
            f"Jadwal otomatis disimpan ({'Aktif' if updated['enabled'] else 'Nonaktif'}, "
            f"pukul {updated['hour_wib']:02d}:00 WIB)."
        ),
        "jadwal": updated,
    }


@router.post("/notifikasi/kirim-ringkasan-harian")
async def api_trigger_ringkasan_harian(
    data: TriggerRingkasanInput,
    _admin: Dict[str, Any] = Depends(require_admin),
):
    hasil = await jalankan_pengiriman_ringkasan_harian(
        chat_id_override=data.chat_id,
        batches_override=data.batches,
        mark_sent=False,
    )
    if hasil.get("sent"):
        return {
            "status": "success",
            "message": "Ringkasan alert FEFO harian berhasil dikirim ke Telegram!",
            "ringkasan": hasil["ringkasan"],
        }
    return {
        "status": "preview_only",
        "message": hasil.get("reason", "Notifikasi tidak terkirim (cek TELEGRAM_BOT_TOKEN & Chat ID)."),
        "ringkasan": hasil["ringkasan"],
    }
