"""
Background Scheduler Harian FreshLog (WIB) untuk pengiriman otomatis ringkasan alert FEFO ke Telegram.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

from backend.bot import bangun_ringkasan_alert_harian, kirim_pesan_telegram_async
from backend.config import (
    TELEGRAM_AUTO_CHAT_ID,
    TELEGRAM_DAILY_HOUR_WIB,
    TELEGRAM_SCHEDULER_ENABLED,
)
from backend.storage import (
    muat_batch_aktif_untuk_alert,
    muat_konfigurasi_scheduler,
    simpan_konfigurasi_scheduler,
)
from backend.timezone_utils import now_wib, today_wib_str

logger = logging.getLogger(__name__)

_scheduler_task: Optional[asyncio.Task] = None


def get_scheduler_config() -> Dict[str, Any]:
    return muat_konfigurasi_scheduler(
        default_chat_id=TELEGRAM_AUTO_CHAT_ID,
        default_hour=TELEGRAM_DAILY_HOUR_WIB,
        default_enabled=TELEGRAM_SCHEDULER_ENABLED,
    )


def update_scheduler_config(
    enabled: bool,
    chat_id: str,
    hour_wib: int,
) -> Dict[str, Any]:
    current = get_scheduler_config()
    current["enabled"] = bool(enabled)
    current["chat_id"] = str(chat_id or "").strip()
    current["hour_wib"] = max(0, min(23, int(hour_wib)))
    return simpan_konfigurasi_scheduler(current)


async def jalankan_pengiriman_ringkasan_harian(
    chat_id_override: Optional[str] = None,
    batches_override: Optional[List[Dict[str, Any]]] = None,
    mark_sent: bool = True,
) -> Dict[str, Any]:
    cfg = get_scheduler_config()
    target_chat_id = (chat_id_override or cfg.get("chat_id") or "").strip()
    batches = batches_override if batches_override is not None else muat_batch_aktif_untuk_alert()
    ringkasan = bangun_ringkasan_alert_harian(batches)

    if not target_chat_id:
        return {
            "sent": False,
            "reason": "Chat ID Telegram otomatis belum dikonfigurasi.",
            "ringkasan": ringkasan,
        }

    hasil_tg = await kirim_pesan_telegram_async(target_chat_id, ringkasan["pesan_html"])
    if hasil_tg.get("ok"):
        if mark_sent:
            cfg["last_sent_date"] = today_wib_str()
            simpan_konfigurasi_scheduler(cfg)
        return {
            "sent": True,
            "chat_id": target_chat_id,
            "ringkasan": ringkasan,
        }

    return {
        "sent": False,
        "reason": hasil_tg.get("description", "Gagal mengirim pesan Telegram"),
        "ringkasan": ringkasan,
    }


async def _scheduler_loop() -> None:
    logger.info("FreshLog Daily Telegram Alert Scheduler aktif (cek tiap 60 detik, WIB).")
    while True:
        try:
            cfg = get_scheduler_config()
            sekarang = now_wib()
            hari_ini = sekarang.date().isoformat()
            if (
                cfg.get("enabled")
                and cfg.get("chat_id")
                and sekarang.hour >= int(cfg.get("hour_wib", 7))
                and cfg.get("last_sent_date") != hari_ini
            ):
                logger.info(
                    "Memicu pengiriman otomatis ringkasan FEFO harian pukul %02d:00 WIB ke %s",
                    cfg["hour_wib"],
                    cfg["chat_id"],
                )
                await jalankan_pengiriman_ringkasan_harian(mark_sent=True)
        except asyncio.CancelledError:
            logger.info("FreshLog Daily Telegram Alert Scheduler dihentikan.")
            raise
        except Exception as exc:
            logger.error("Kesalahan pada loop scheduler Telegram: %s", exc)

        await asyncio.sleep(60)


def start_scheduler() -> None:
    global _scheduler_task
    if _scheduler_task is None or _scheduler_task.done():
        _scheduler_task = asyncio.create_task(_scheduler_loop())


async def stop_scheduler() -> None:
    global _scheduler_task
    if _scheduler_task is not None and not _scheduler_task.done():
        _scheduler_task.cancel()
        try:
            await _scheduler_task
        except asyncio.CancelledError:
            pass
    _scheduler_task = None
