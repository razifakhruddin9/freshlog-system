"""
Lapisan Persistensi Terpadu FreshLog (Supabase Cloud + Fallback JSON Atomik).
Menjamin data `dampak_pangan`, status batch, jadwal notifikasi, dan riwayat transaksi
tidak hilang saat redeploy/restart container Railway.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from backend.config import DATA_DIR, SUPABASE_KEY, SUPABASE_URL

logger = logging.getLogger(__name__)

DAMPAK_PANGAN_FILE = DATA_DIR / "dampak_pangan.json"
BATCHES_STATE_FILE = DATA_DIR / "batches_state.json"
SCHEDULER_CONFIG_FILE = DATA_DIR / "scheduler_config.json"


def _supabase_enabled() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def _supabase_headers(upsert: bool = False) -> Dict[str, str]:
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
    }
    if upsert:
        headers["Prefer"] = "resolution=merge-duplicates,return=minimal"
    return headers


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(path.parent),
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            json.dump(data, tmp, indent=2, ensure_ascii=False)
            tmp_path = tmp.name
        os.replace(tmp_path, path)
    except Exception as exc:
        logger.error("Gagal menyimpan %s: %s", path.name, exc)
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as exc:
        logger.warning("Gagal membaca %s: %s", path.name, exc)
        return default


# ── 1. Dampak Pangan (Single Source of Truth) ─────────────────────────────────
def muat_dampak_pangan() -> List[Dict[str, Any]]:
    """Muat daftar dampak pangan dari Supabase (jika aktif) atau fallback JSON lokal."""
    local_data = _read_json(DAMPAK_PANGAN_FILE, [])
    if not isinstance(local_data, list):
        local_data = []
    local_clean = [
        d
        for d in local_data
        if isinstance(d, dict) and not str(d.get("id", "")).startswith("DP-2026110")
    ]

    if _supabase_enabled():
        try:
            res = requests.get(
                f"{SUPABASE_URL}/rest/v1/dampak_pangan?select=*&order=waktu.desc&limit=500",
                headers=_supabase_headers(),
                timeout=6,
            )
            if res.ok:
                cloud_rows = res.json()
                if isinstance(cloud_rows, list) and cloud_rows:
                    merged_map: Dict[str, Dict[str, Any]] = {}
                    for row in cloud_rows:
                        rid = str(row.get("id", ""))
                        if rid:
                            merged_map[rid] = row
                    for row in local_clean:
                        rid = str(row.get("id", ""))
                        if rid and rid not in merged_map:
                            merged_map[rid] = row
                    merged = sorted(
                        merged_map.values(),
                        key=lambda r: str(r.get("waktu") or r.get("tanggal") or ""),
                        reverse=True,
                    )
                    _atomic_write_json(DAMPAK_PANGAN_FILE, merged)
                    return merged
        except requests.RequestException as exc:
            logger.debug("Supabase dampak_pangan offline, memakai cache lokal: %s", exc)

    return local_clean


def simpan_record_dampak_pangan(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Simpan satu record baru dampak pangan ke lokal & sinkronkan ke Supabase."""
    current = muat_dampak_pangan()
    # Cegah duplikasi ID
    existing_ids = {str(r.get("id")) for r in current}
    if str(record.get("id")) not in existing_ids:
        current.insert(0, record)
    _atomic_write_json(DAMPAK_PANGAN_FILE, current)

    if _supabase_enabled():
        try:
            res = requests.post(
                f"{SUPABASE_URL}/rest/v1/dampak_pangan",
                headers=_supabase_headers(upsert=True),
                json=record,
                timeout=6,
            )
            if not res.ok:
                logger.warning(
                    "Sync dampak_pangan ke Supabase gagal (%s): %s",
                    res.status_code,
                    res.text[:200],
                )
        except requests.RequestException as exc:
            logger.debug("Gagal push dampak_pangan ke Supabase: %s", exc)

    return current


# ── 2. State Batch (Idempotency & Status Final) ───────────────────────────────
def muat_state_batches() -> Dict[str, Dict[str, Any]]:
    local_state = _read_json(BATCHES_STATE_FILE, {})
    if not isinstance(local_state, dict):
        local_state = {}

    if _supabase_enabled():
        try:
            res = requests.get(
                f"{SUPABASE_URL}/rest/v1/batch?select=batch_id,produk,sisa_stok,tanggal_kedaluwarsa,kategori,status,is_final,updated_at&limit=500",
                headers=_supabase_headers(),
                timeout=6,
            )
            if res.ok:
                rows = res.json()
                if isinstance(rows, list):
                    for r in rows:
                        bid = str(r.get("batch_id", "")).strip()
                        if not bid:
                            continue
                        status_val = str(r.get("status") or "AKTIF").upper()
                        local_entry = local_state.get(bid, {})
                        # Pertahankan status final jika lokal sudah final
                        if local_entry.get("status") in {"TERJUAL", "DONASI", "BUSUK"}:
                            status_val = local_entry["status"]
                        local_state[bid] = {
                            "batch_id": bid,
                            "produk": r.get("produk") or local_entry.get("produk", ""),
                            "sisa_stok": float(r.get("sisa_stok") or 0),
                            "tanggal_kedaluwarsa": r.get("tanggal_kedaluwarsa") or local_entry.get("tanggal_kedaluwarsa", ""),
                            "kategori": r.get("kategori") or local_entry.get("kategori", "Makanan Fresh"),
                            "status": status_val,
                            "is_final": bool(r.get("is_final") or status_val in {"TERJUAL", "DONASI", "BUSUK"}),
                            "updated_at": r.get("updated_at") or local_entry.get("updated_at", ""),
                        }
        except requests.RequestException as exc:
            logger.debug("Supabase batch state offline: %s", exc)

    return local_state


def simpan_state_batch(batch_id: str, state: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    batches = _read_json(BATCHES_STATE_FILE, {})
    if not isinstance(batches, dict):
        batches = {}
    batches[batch_id] = state
    _atomic_write_json(BATCHES_STATE_FILE, batches)

    if _supabase_enabled():
        try:
            patch_payload = {
                "sisa_stok": float(state.get("sisa_stok", 0)),
                "status": state.get("status", "AKTIF"),
                "is_final": bool(state.get("status") in {"TERJUAL", "DONASI", "BUSUK"}),
                "updated_at": state.get("updated_at"),
            }
            res = requests.patch(
                f"{SUPABASE_URL}/rest/v1/batch?batch_id=eq.{requests.utils.quote(batch_id)}",
                headers=_supabase_headers(),
                json=patch_payload,
                timeout=6,
            )
            if not res.ok:
                # Fallback jika kolom status/is_final belum dimigrasi di Supabase lama
                requests.patch(
                    f"{SUPABASE_URL}/rest/v1/batch?batch_id=eq.{requests.utils.quote(batch_id)}",
                    headers=_supabase_headers(),
                    json={"sisa_stok": float(state.get("sisa_stok", 0))},
                    timeout=6,
                )
        except requests.RequestException as exc:
            logger.debug("Gagal sync state batch ke Supabase: %s", exc)

    return batches


# ── 3. Penarikan Transaksi Riil dari Supabase (untuk /riwayat & Scheduler) ────
def muat_transaksi_supabase(tahun: int) -> Dict[str, List[Dict[str, Any]]]:
    """Ambil transaksi sales & purchases dari Supabase untuk agregasi grafik riil."""
    hasil: Dict[str, List[Dict[str, Any]]] = {"sales": [], "purchases": []}
    if not _supabase_enabled():
        return hasil

    start_iso = f"{tahun}-01-01T00:00:00Z"
    end_iso = f"{tahun}-12-31T23:59:59Z"
    try:
        res_sales = requests.get(
            f"{SUPABASE_URL}/rest/v1/sales?select=waktu,items,total_pendapatan&waktu=gte.{start_iso}&waktu=lte.{end_iso}&limit=2000",
            headers=_supabase_headers(),
            timeout=6,
        )
        if res_sales.ok and isinstance(res_sales.json(), list):
            hasil["sales"] = res_sales.json()

        res_purchases = requests.get(
            f"{SUPABASE_URL}/rest/v1/purchases?select=waktu,items,total_biaya&waktu=gte.{start_iso}&waktu=lte.{end_iso}&limit=2000",
            headers=_supabase_headers(),
            timeout=6,
        )
        if res_purchases.ok and isinstance(res_purchases.json(), list):
            hasil["purchases"] = res_purchases.json()
    except requests.RequestException as exc:
        logger.debug("Gagal memuat transaksi riil dari Supabase: %s", exc)

    return hasil


def muat_batch_aktif_untuk_alert() -> List[Dict[str, Any]]:
    """Ambil daftar batch aktif (stok > 0 dan punya tanggal exp) untuk alert harian."""
    state = muat_state_batches()
    aktif: List[Dict[str, Any]] = []
    for bid, item in state.items():
        sisa = float(item.get("sisa_stok", 0) or 0)
        exp = str(item.get("tanggal_kedaluwarsa", "") or "").strip()
        status_b = str(item.get("status", "AKTIF")).upper()
        if sisa > 0 and exp and status_b not in {"TERJUAL", "DONASI", "BUSUK"}:
            aktif.append(
                {
                    "batch_id": bid,
                    "produk": item.get("produk") or bid,
                    "sisa_stok": sisa,
                    "tanggal_kedaluwarsa": exp,
                }
            )
    return aktif


# ── 4. Konfigurasi Scheduler Notifikasi Telegram ──────────────────────────────
def muat_konfigurasi_scheduler(default_chat_id: str = "", default_hour: int = 7, default_enabled: bool = True) -> Dict[str, Any]:
    saved = _read_json(SCHEDULER_CONFIG_FILE, {})
    if not isinstance(saved, dict):
        saved = {}
    return {
        "enabled": bool(saved.get("enabled", default_enabled)),
        "chat_id": str(saved.get("chat_id", default_chat_id) or "").strip(),
        "hour_wib": int(saved.get("hour_wib", default_hour)),
        "last_sent_date": str(saved.get("last_sent_date", "") or ""),
    }


def simpan_konfigurasi_scheduler(config: Dict[str, Any]) -> Dict[str, Any]:
    clean = {
        "enabled": bool(config.get("enabled", True)),
        "chat_id": str(config.get("chat_id", "") or "").strip(),
        "hour_wib": max(0, min(23, int(config.get("hour_wib", 7)))),
        "last_sent_date": str(config.get("last_sent_date", "") or ""),
    }
    _atomic_write_json(SCHEDULER_CONFIG_FILE, clean)
    return clean
