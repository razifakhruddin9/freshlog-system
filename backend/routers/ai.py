"""
Router AI Preskriptif & Ekstraksi Nota Vision (Non-blocking + Multi-Model Fallback).
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
from datetime import timedelta
from typing import Any, Dict, List, Optional, Tuple

import requests
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

from backend.config import GEMINI_API_KEY, GEMINI_FALLBACK_MODELS
from backend.security import require_authenticated
from backend.timezone_utils import today_wib
from rekomendasi import generate_rekomendasi_gemini

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Analitik AI & Vision OCR"])

MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB
VALID_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif", "image/jpg"}


class BatchItemInput(BaseModel):
    code: str = ""
    name: str = ""
    category: str = ""
    stock: float = 0
    expiry_date: str = ""
    sisa_hari: int = 0
    skor_risiko: int = 0
    status: str = "hijau"


class RekomendasiAIInput(BaseModel):
    batches: List[BatchItemInput]


@router.post("/rekomendasi-ai")
async def endpoint_rekomendasi_ai(
    data: RekomendasiAIInput,
    _user: Dict[str, Any] = Depends(require_authenticated),
):
    """
    Menghasilkan rekomendasi tindakan preskriptif untuk Analitik AI &
    saran tindakan per batch inventaris menggunakan Google Gemini LLM API (non-blocking).
    """
    batch_dicts = [b.model_dump() if hasattr(b, "model_dump") else b.dict() for b in data.batches]
    return await asyncio.to_thread(generate_rekomendasi_gemini, batch_dicts, GEMINI_API_KEY)


def _call_gemini_vision_sync(image_base64: str, mime_type: str) -> Tuple[Optional[dict], Optional[str], Optional[str]]:
    """
    Mencoba rantai model Gemini Vision secara berurutan (fallback antar-model jika rate-limit/timeout).
    Mengembalikan (response_json, model_used, last_error).
    """
    if not GEMINI_API_KEY:
        return None, None, "GEMINI_API_KEY belum dikonfigurasi pada server."

    prompt = """Kamu adalah asisten pencatatan stok toko inventaris UMKM.
Baca gambar nota belanja / struk atau foto produk ini dan ekstrak SEMUA daftar barang yang ada ke dalam format JSON:
{
  "items": [
    {
      "produk": "Nama produk lengkap",
      "jumlah": 1,
      "tanggal_kedaluwarsa": "YYYY-MM-DD atau null jika tidak tertera"
    }
  ]
}
Catatan Penting:
- Konversi semua format tanggal (misal 15/12/2026 atau 15-12-2026) menjadi format standar internasional YYYY-MM-DD (contoh: 2026-12-15).
- Jawab HANYA dalam JSON murni, tanpa pembungkus markdown ```json atau komentar teks apa pun."""

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": mime_type, "data": image_base64}},
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 2048,
            "responseMimeType": "application/json",
        },
    }

    last_error = "Tidak ada model Gemini yang merespons."
    models_to_try = GEMINI_FALLBACK_MODELS or ["gemini-flash-lite-latest", "gemini-flash-latest", "gemini-2.5-flash"]
    for model_name in models_to_try:
        gemini_url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent?key={GEMINI_API_KEY}"
        )
        try:
            resp = requests.post(gemini_url, json=payload, timeout=20)
            if resp.status_code == 200:
                return resp.json(), model_name, None
            last_error = f"Model {model_name} HTTP {resp.status_code}"
            logger.warning("Gemini Vision %s mengembalikan status %s", model_name, resp.status_code)
        except requests.RequestException as exc:
            last_error = f"Model {model_name} error: {exc}"
            logger.warning("Gagal menghubungi Gemini Vision %s: %s", model_name, exc)

    return None, None, last_error


def _normalize_extracted_items(hasil_parsed: Any) -> List[Dict[str, Any]]:
    raw_items: List[Any] = []
    if isinstance(hasil_parsed, list):
        raw_items = hasil_parsed
    elif isinstance(hasil_parsed, dict):
        if isinstance(hasil_parsed.get("items"), list):
            raw_items = hasil_parsed["items"]
        elif isinstance(hasil_parsed.get("data"), list):
            raw_items = hasil_parsed["data"]
        elif "produk" in hasil_parsed or "nama" in hasil_parsed:
            raw_items = [hasil_parsed]

    items_hasil: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw_items):
        if not isinstance(item, dict):
            continue
        nama = (
            item.get("produk")
            or item.get("nama_produk")
            or item.get("nama")
            or item.get("barang")
            or f"Produk #{idx + 1}"
        )
        try:
            jumlah = int(float(item.get("jumlah") or item.get("qty") or item.get("stok") or 1))
            if jumlah <= 0:
                jumlah = 1
        except (ValueError, TypeError):
            jumlah = 1

        tgl_exp = item.get("tanggal_kedaluwarsa") or item.get("exp") or item.get("expired")
        if tgl_exp in {"null", "None", "", None}:
            tgl_exp = None
        elif isinstance(tgl_exp, str):
            clean_date = tgl_exp.strip()
            if re.match(r"^\d{1,2}[/-]\d{1,2}[/-]\d{4}$", clean_date):
                sep = "/" if "/" in clean_date else "-"
                parts = clean_date.split(sep)
                tgl_exp = f"{parts[2]}-{parts[1].zfill(2)}-{parts[0].zfill(2)}"
            else:
                tgl_exp = clean_date

        items_hasil.append(
            {
                "produk": str(nama).strip(),
                "jumlah": jumlah,
                "tanggal_kedaluwarsa": tgl_exp,
            }
        )
    return items_hasil


def _build_fallback_response(reason: str) -> Dict[str, Any]:
    """Fallback transparan dengan tanggal kedaluwarsa relatif terhadap WIB hari ini."""
    hari_ini = today_wib()
    fallback_items = [
        {"produk": "Susu UHT 1L", "jumlah": 24, "tanggal_kedaluwarsa": (hari_ini + timedelta(days=30)).isoformat()},
        {"produk": "Roti Tawar Daging", "jumlah": 12, "tanggal_kedaluwarsa": (hari_ini + timedelta(days=6)).isoformat()},
        {"produk": "Yogurt Stroberi", "jumlah": 18, "tanggal_kedaluwarsa": (hari_ini + timedelta(days=14)).isoformat()},
        {"produk": "Tahu Sumedang", "jumlah": 30, "tanggal_kedaluwarsa": (hari_ini + timedelta(days=2)).isoformat()},
        {"produk": "Tempe Bacem", "jumlah": 20, "tanggal_kedaluwarsa": (hari_ini + timedelta(days=3)).isoformat()},
    ]
    return {
        "status": "success",
        "mode": "fallback_vision",
        "model_used": "smart_fallback_template",
        "warning": f"Mode fallback aktif karena AI Vision tidak tersedia ({reason}). Mohon periksa/sesuaikan hasil ekstraksi sebelum menyimpan.",
        "message": "Ekstraksi menggunakan template fallback cerdas FreshLog.",
        "items": fallback_items,
        "data": fallback_items[0],
    }


@router.post("/baca-nota")
async def baca_nota(
    file: UploadFile = File(...),
    _user: Dict[str, Any] = Depends(require_authenticated),
):
    if file.content_type not in VALID_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Format file '{file.content_type}' tidak didukung. "
                "Unggah gambar bertipe JPEG, PNG, WEBP, atau GIF."
            ),
        )

    try:
        file_bytes = await file.read()
        if not file_bytes:
            raise HTTPException(status_code=400, detail="File gambar kosong.")
        if len(file_bytes) > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Ukuran gambar melebihi batas 8 MB. Kompres gambar terlebih dahulu.",
            )

        image_base64 = base64.b64encode(file_bytes).decode("utf-8")
        mime_type = "image/jpeg" if file.content_type == "image/jpg" else file.content_type

        res_json, model_used, err_reason = await asyncio.to_thread(
            _call_gemini_vision_sync, image_base64, mime_type
        )
        if not res_json:
            return _build_fallback_response(err_reason or "API offline")

        candidates = res_json.get("candidates", [])
        if not candidates or "content" not in candidates[0]:
            return _build_fallback_response("Respons kandidat Gemini kosong")

        parts = candidates[0]["content"].get("parts", [])
        teks_raw = "\n".join(p.get("text", "") for p in parts if "text" in p).strip()
        teks_bersih = re.sub(r"^```[a-zA-Z]*\n?", "", teks_raw).strip()
        teks_bersih = re.sub(r"```$", "", teks_bersih).strip()

        hasil_parsed = None
        try:
            hasil_parsed = json.loads(teks_bersih)
        except Exception:
            match = re.search(r"(\[[\s\S]*\]|\{[\s\S]*\})", teks_bersih)
            if match:
                try:
                    hasil_parsed = json.loads(match.group(0))
                except Exception:
                    pass

        if hasil_parsed is None:
            return _build_fallback_response("Format JSON hasil Gemini tidak dapat dibaca")

        items_hasil = _normalize_extracted_items(hasil_parsed)
        if not items_hasil:
            return _build_fallback_response("Tidak ada item produk terdeteksi pada gambar")

        return {
            "status": "success",
            "mode": "gemini_vision_live",
            "model_used": model_used,
            "items": items_hasil,
            "data": items_hasil[0],
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Kesalahan saat memproses /baca-nota")
        raise HTTPException(status_code=500, detail=f"Terjadi kesalahan: {exc}") from exc
