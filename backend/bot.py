"""
Modul Integrasi Bot Telegram FreshLog.
Menggunakan timeout eksplisit dan wrapper async agar tidak memblokir event loop FastAPI.
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import date
from typing import Any, Dict, List

import requests

from backend.timezone_utils import today_wib

logger = logging.getLogger(__name__)


def _get_bot_token() -> str:
    return os.getenv("TELEGRAM_BOT_TOKEN", "").strip()


def kirim_pesan_telegram(chat_id: str, pesan: str, timeout: int = 10) -> Dict[str, Any]:
    """Kirim pesan HTML ke Telegram secara sinkron dengan timeout dan penanganan error."""
    bot_token = _get_bot_token()
    if not bot_token:
        return {"ok": False, "description": "Token bot Telegram belum dikonfigurasi di .env"}

    clean_chat_id = str(chat_id or "").strip()
    if not clean_chat_id:
        return {"ok": False, "description": "Chat ID Telegram wajib diisi"}

    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = {
        "chat_id": clean_chat_id,
        "text": pesan,
        "parse_mode": "HTML",
    }
    try:
        response = requests.post(url, json=payload, timeout=timeout)
        try:
            return response.json()
        except ValueError:
            return {"ok": False, "description": f"Respons tidak valid (HTTP {response.status_code})"}
    except requests.Timeout:
        logger.warning("Timeout saat mengirim pesan Telegram ke %s", clean_chat_id)
        return {"ok": False, "description": "Timeout menghubungi server Telegram API"}
    except requests.RequestException as exc:
        logger.error("Gagal menghubungi Telegram API: %s", exc)
        return {"ok": False, "description": f"Koneksi Telegram gagal: {exc}"}


async def kirim_pesan_telegram_async(chat_id: str, pesan: str, timeout: int = 10) -> Dict[str, Any]:
    """Versi non-blocking untuk dipanggil dari endpoint async FastAPI atau scheduler."""
    return await asyncio.to_thread(kirim_pesan_telegram, chat_id, pesan, timeout)


def bangun_ringkasan_alert_harian(batches: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Mengelompokkan batch aktif ke dalam 3 kategori tindakan resmi FreshLog:
    - H-0 / Expired (<= 0 hari): Pemusnahan Limbah
    - H-1 s/d H-3: Donasi Limbah Pangan
    - H-4 s/d H-7: Diskon Bertahap FEFO
    """
    hari_ini = today_wib()
    expired_list: List[str] = []
    donasi_list: List[str] = []
    diskon_list: List[str] = []

    for b in batches:
        stok = float(b.get("sisa_stok", b.get("stock", 0)) or 0)
        if stok <= 0:
            continue
        exp_str = str(b.get("tanggal_kedaluwarsa") or b.get("expiry_date") or "").strip()
        if not exp_str:
            continue
        try:
            tgl_exp = date.fromisoformat(exp_str[:10])
        except ValueError:
            continue

        sisa_hari = (tgl_exp - hari_ini).days
        produk = str(b.get("produk") or b.get("name") or "Produk")
        kode = str(b.get("batch_id") or b.get("code") or "-")
        baris = f"• <b>{produk}</b> (<code>{kode}</code>) — {int(stok) if stok.is_integer() else stok} unit (Exp: {exp_str[:10]})"

        if sisa_hari <= 0:
            expired_list.append(baris)
        elif 1 <= sisa_hari <= 3:
            donasi_list.append(f"{baris} [H-{sisa_hari}]")
        elif 4 <= sisa_hari <= 7:
            diskon_list.append(f"{baris} [H-{sisa_hari}]")

    total_alert = len(expired_list) + len(donasi_list) + len(diskon_list)
    tanggal_fmt = hari_ini.strftime("%d/%m/%Y")

    bagian = [f"<b>🌱 FreshLog Daily FEFO Alert ({tanggal_fmt} WIB)</b>"]
    if total_alert == 0:
        bagian.append("✅ Seluruh stok aktif berada dalam kondisi aman (&gt; 7 hari sebelum kedaluwarsa).")
    else:
        if expired_list:
            bagian.append("\n<b>🔴 H-0 / Kedaluwarsa (Wajib Pemusnahan):</b>")
            bagian.extend(expired_list[:10])
        if donasi_list:
            bagian.append("\n<b>🟠 H-1 s/d H-3 (Prioritas Donasi Pangan):</b>")
            bagian.extend(donasi_list[:10])
        if diskon_list:
            bagian.append("\n<b>🟡 H-4 s/d H-7 (Aktifkan Diskon Bertahap FEFO):</b>")
            bagian.extend(diskon_list[:10])
        bagian.append("\n<i>Buka Dashboard FreshLog -> Analitik AI untuk mengeksekusi tindakan batch.</i>")

    return {
        "tanggal_wib": hari_ini.isoformat(),
        "total_alert": total_alert,
        "expired_count": len(expired_list),
        "donasi_count": len(donasi_list),
        "diskon_count": len(diskon_list),
        "pesan_html": "\n".join(bagian),
    }
