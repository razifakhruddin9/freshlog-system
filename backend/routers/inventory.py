"""
Router Inventaris, Skor Risiko FEFO, Prediksi Restock, Riwayat Transaksi, & Dampak Pangan.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, field_validator

from backend.security import require_authenticated
from backend.storage import (
    muat_dampak_pangan,
    muat_state_batches,
    muat_transaksi_supabase,
    simpan_record_dampak_pangan,
    simpan_state_batch,
)
from backend.timezone_utils import iso_now_wib, now_wib, today_wib_str
from rekomendasi import tentukan_saran
from restock import hitung_restock
from riwayat import hitung_riwayat, hitung_riwayat_riil
from skor_risiko import hitung_skor_risiko

router = APIRouter(tags=["Inventaris & FEFO"])


# ── Skema Validasi ────────────────────────────────────────────────────────────
class BatchInput(BaseModel):
    batch_id: str
    produk: str
    sisa_stok: float
    tanggal_kedaluwarsa: str
    penjualan_14_hari: List[float]

    @field_validator("sisa_stok")
    @classmethod
    def stok_tidak_negatif(cls, v: float) -> float:
        if v < 0:
            raise ValueError("sisa_stok tidak boleh negatif.")
        return v

    @field_validator("tanggal_kedaluwarsa")
    @classmethod
    def format_tanggal_valid(cls, v: str) -> str:
        try:
            date.fromisoformat(v)
        except ValueError as exc:
            raise ValueError("tanggal_kedaluwarsa harus format YYYY-MM-DD") from exc
        return v

    @field_validator("penjualan_14_hari")
    @classmethod
    def penjualan_tidak_kosong(cls, v: List[float]) -> List[float]:
        if len(v) == 0:
            raise ValueError("penjualan_14_hari tidak boleh daftar kosong.")
        if any(x < 0 for x in v):
            raise ValueError("Nilai penjualan tidak boleh negatif.")
        return v


class RestockInput(BaseModel):
    produk: str
    sisa_stok: float
    penjualan_14_hari: List[float]
    hari_target: int = 14

    @field_validator("sisa_stok")
    @classmethod
    def stok_tidak_negatif(cls, v: float) -> float:
        if v < 0:
            raise ValueError("sisa_stok tidak boleh negatif.")
        return v

    @field_validator("penjualan_14_hari")
    @classmethod
    def penjualan_tidak_kosong(cls, v: List[float]) -> List[float]:
        if len(v) == 0:
            raise ValueError("penjualan_14_hari tidak boleh daftar kosong.")
        if any(x < 0 for x in v):
            raise ValueError("Nilai penjualan tidak boleh negatif.")
        return v

    @field_validator("hari_target")
    @classmethod
    def hari_target_valid(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("hari_target harus lebih dari 0.")
        return v


class CatatAksiAkhirBatchInput(BaseModel):
    batch_id: str
    produk: str
    aksi: str  # "TERJUAL", "DONASI", "BUSUK"
    qty_kg: float
    nilai_rupiah: int
    user_id: str = "admin"


class PenjualanNormalDampakInput(BaseModel):
    batch_id: str
    produk: str
    qty_kg: float
    nilai_rupiah: int
    sisa_stok: float = 0.0
    user_id: str = "admin"


# ── Endpoint Risiko FEFO ──────────────────────────────────────────────────────
@router.post("/risiko")
def hitung_risiko(data: BatchInput):
    hasil_skor = hitung_skor_risiko(
        sisa_stok=data.sisa_stok,
        tanggal_kedaluwarsa=data.tanggal_kedaluwarsa,
        penjualan_14_hari=data.penjualan_14_hari,
    )
    hasil_saran = tentukan_saran(
        status=hasil_skor["status"],
        sisa_hari=hasil_skor["sisa_hari"],
        sisa_stok=data.sisa_stok,
        nama_produk=data.produk,
    )
    return {
        "batch_id": data.batch_id,
        "produk": data.produk,
        "skor_risiko": hasil_skor["skor_risiko"],
        "status": hasil_skor["status"],
        "perkiraan_terjual_sampai_exp": hasil_skor["perkiraan_terjual"],
        "sisa_hari": hasil_skor["sisa_hari"],
        "saran_tindakan": hasil_saran["saran"],
        "prioritas": hasil_saran["prioritas"],
        "catatan": hasil_skor.get("catatan", ""),
    }


# ── Endpoint Restock ──────────────────────────────────────────────────────────
@router.post("/restock")
def prediksi_restock(data: RestockInput):
    hasil = hitung_restock(
        sisa_stok=data.sisa_stok,
        penjualan_14_hari=data.penjualan_14_hari,
        hari_target=data.hari_target,
    )
    return {
        "produk": data.produk,
        "rata_rata_harian": hasil["rata_rata_harian"],
        "sisa_stok": data.sisa_stok,
        "estimasi_habis_hari": hasil["estimasi_habis_hari"],
        "saran_belanja": hasil["saran_belanja"],
        "catatan": hasil["catatan"],
    }


# ── Endpoint Riwayat Pembelian & Penjualan (Riil Supabase -> Fallback) ────────
@router.get("/riwayat")
def get_riwayat(tahun: int = 2026):
    if tahun < 2000 or tahun > 2100:
        raise HTTPException(status_code=400, detail="Tahun tidak valid (harus 2000-2100).")

    trx = muat_transaksi_supabase(tahun)
    if trx["sales"] or trx["purchases"]:
        return hitung_riwayat_riil(tahun, sales=trx["sales"], purchases=trx["purchases"])
    return hitung_riwayat(tahun)


# ── Endpoint Dampak Pangan & Aksi Akhir Batch ─────────────────────────────────
@router.post("/dampak-pangan/catat-aksi-akhir")
def endpoint_catat_aksi_akhir(
    data: CatatAksiAkhirBatchInput,
    current_user: Dict[str, Any] = Depends(require_authenticated),
):
    batch_id = data.batch_id.strip()
    if not batch_id:
        raise HTTPException(status_code=400, detail="batch_id tidak boleh kosong.")

    aksi_upper = data.aksi.strip().upper()
    if aksi_upper not in {"TERJUAL", "DONASI", "BUSUK"}:
        raise HTTPException(status_code=400, detail="Aksi harus berupa TERJUAL, DONASI, atau BUSUK.")

    # 1. Idempotensi status final
    batches = muat_state_batches()
    if batch_id in batches:
        current_status = str(batches[batch_id].get("status", "AKTIF")).upper()
        if current_status in {"TERJUAL", "DONASI", "BUSUK"}:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Batch '{batch_id}' sudah berstatus final ({current_status}). "
                    "Aksi tidak dapat diproses lagi (idempotent)."
                ),
            )

    # 2. Simpan state batch final (WIB + Sync Supabase)
    now_iso = iso_now_wib()
    today_str = today_wib_str()
    existing = batches.get(batch_id, {})
    new_state = {
        "batch_id": batch_id,
        "produk": data.produk,
        "sisa_stok": 0.0,
        "tanggal_kedaluwarsa": existing.get("tanggal_kedaluwarsa", ""),
        "kategori": existing.get("kategori", "Makanan Fresh"),
        "status": aksi_upper,
        "is_final": True,
        "updated_at": now_iso,
    }
    simpan_state_batch(batch_id, new_state)

    # 3. Simpan record ke tabel dampak_pangan (Single Source of Truth)
    tipe_dampak = "TIDAK_TERSELAMATKAN" if aksi_upper == "BUSUK" else "TERSELAMATKAN"
    actor = current_user.get("sub") if not current_user.get("is_demo_fallback") else (data.user_id or "admin")
    record_id = f"DP-{now_wib().strftime('%Y%m%d%H%M%S')}-{batch_id}"
    record_baru = {
        "id": record_id,
        "batch_id": batch_id,
        "produk": data.produk,
        "qty_kg": float(data.qty_kg),
        "nilai_rupiah": int(data.nilai_rupiah),
        "tipe": tipe_dampak,
        "aksi": aksi_upper,
        "tanggal": today_str,
        "waktu": now_iso,
        "user_id": actor,
    }
    simpan_record_dampak_pangan(record_baru)

    return {
        "status": "success",
        "message": f"Batch {batch_id} berhasil dicatat sebagai {aksi_upper}.",
        "record": record_baru,
        "batch": new_state,
    }


@router.post("/dampak-pangan/penjualan-normal")
def endpoint_penjualan_normal_dampak(
    data: PenjualanNormalDampakInput,
    current_user: Dict[str, Any] = Depends(require_authenticated),
):
    batch_id = data.batch_id.strip()
    batches = muat_state_batches()
    existing = batches.get(batch_id, {})
    sisa_baru = max(0.0, float(data.sisa_stok))
    now_iso = iso_now_wib()
    today_str = today_wib_str()

    status_baru = "TERJUAL" if sisa_baru <= 0 else "AKTIF"
    new_state = {
        "batch_id": batch_id,
        "produk": data.produk,
        "sisa_stok": sisa_baru,
        "tanggal_kedaluwarsa": existing.get("tanggal_kedaluwarsa", ""),
        "kategori": existing.get("kategori", "Makanan Fresh"),
        "status": status_baru,
        "is_final": sisa_baru <= 0,
        "updated_at": now_iso,
    }
    simpan_state_batch(batch_id, new_state)

    actor = current_user.get("sub") if not current_user.get("is_demo_fallback") else (data.user_id or "admin")
    record_id = f"DP-KASIR-{now_wib().strftime('%Y%m%d%H%M%S')}-{batch_id}"
    record_baru = {
        "id": record_id,
        "batch_id": batch_id,
        "produk": data.produk,
        "qty_kg": float(data.qty_kg),
        "nilai_rupiah": int(data.nilai_rupiah),
        "tipe": "TERSELAMATKAN",
        "aksi": "TERJUAL",
        "tanggal": today_str,
        "waktu": now_iso,
        "user_id": actor,
    }
    simpan_record_dampak_pangan(record_baru)

    return {"status": "success", "record": record_baru, "batch": new_state}


@router.get("/dampak-pangan/list")
def endpoint_get_dampak_pangan():
    return {"status": "success", "data": muat_dampak_pangan()}
