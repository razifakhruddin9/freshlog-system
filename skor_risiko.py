from datetime import date
from typing import Optional

from backend.timezone_utils import today_wib


def hitung_skor_risiko(
    sisa_stok,
    tanggal_kedaluwarsa,
    penjualan_14_hari,
    hari_ini: Optional[date] = None,
):
    """
    Menghitung skor risiko kedaluwarsa untuk satu batch produk menggunakan zona waktu WIB (Asia/Jakarta).

    Parameter:
    - sisa_stok           : int/float, jumlah stok yang masih ada
    - tanggal_kedaluwarsa : str, format "YYYY-MM-DD"
    - penjualan_14_hari   : list of float/int, angka penjualan 14 hari terakhir
    - hari_ini            : date opsional (default: today_wib())

    Mengembalikan:
    - dict berisi skor_risiko, status, perkiraan_terjual, sisa_hari, catatan
    """

    # ── 1. Hitung sisa hari sampai kedaluwarsa (WIB / Asia/Jakarta) ─────────
    tanggal_acuan = hari_ini or today_wib()
    tgl_exp = date.fromisoformat(str(tanggal_kedaluwarsa)[:10])
    sisa_hari = (tgl_exp - tanggal_acuan).days

    # ── 2. Kasus ganjil: produk sudah kedaluwarsa ───────────────────────────
    if sisa_hari <= 0:
        return {
            "skor_risiko": 100,
            "status": "merah",
            "perkiraan_terjual": 0,
            "sisa_hari": sisa_hari,
            "catatan": "Produk sudah kedaluwarsa",
        }

    # ── 3. Kasus ganjil: stok kosong ────────────────────────────────────────
    if sisa_stok <= 0:
        return {
            "skor_risiko": 0,
            "status": "hijau",
            "perkiraan_terjual": 0,
            "sisa_hari": sisa_hari,
            "catatan": "Stok sudah habis, tidak ada risiko terbuang.",
        }

    # ── 4. Hitung rata-rata penjualan harian ────────────────────────────────
    if len(penjualan_14_hari) == 0 or sum(penjualan_14_hari) == 0:
        rata_rata_harian = 0.0
    else:
        rata_rata_harian = sum(penjualan_14_hari) / len(penjualan_14_hari)

    # ── 5. Perkiraan terjual sampai kedaluwarsa ─────────────────────────────
    perkiraan_terjual = rata_rata_harian * sisa_hari

    # ── 6. Hitung rasio risiko ──────────────────────────────────────────────
    stok_tidak_terjual = max(0, sisa_stok - perkiraan_terjual)
    rasio_risiko = stok_tidak_terjual / sisa_stok

    # ── 7. Ubah rasio menjadi skor 0-100 ────────────────────────────────────
    skor = round(rasio_risiko * 100)

    # ── 8. Tentukan status berdasarkan skor ─────────────────────────────────
    if skor <= 30:
        status = "hijau"    # aman, tidak perlu tindakan
    elif skor <= 69:
        status = "kuning"   # perlu perhatian
    else:
        status = "merah"    # risiko tinggi, perlu tindakan segera

    return {
        "skor_risiko": skor,
        "status": status,
        "perkiraan_terjual": round(perkiraan_terjual, 2),
        "sisa_hari": sisa_hari,
        "catatan": "",
    }
