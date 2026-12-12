"""Unit tests untuk logika domain inti: skor risiko (WIB), rekomendasi, restock, riwayat, & alert harian."""

from __future__ import annotations

import unittest
from datetime import date, timedelta

from backend.bot import bangun_ringkasan_alert_harian
from backend.timezone_utils import now_wib, today_wib
from rekomendasi import _fallback_rekomendasi, tentukan_saran
from restock import hitung_restock
from riwayat import hitung_riwayat, hitung_riwayat_riil
from skor_risiko import hitung_skor_risiko


class TestDomainLogic(unittest.TestCase):
    def test_wib_timezone_offset_is_plus_7(self):
        dt = now_wib()
        self.assertEqual(dt.utcoffset(), timedelta(hours=7))

    def test_skor_risiko_normal_aman(self):
        acuan = date(2026, 12, 1)
        hasil = hitung_skor_risiko(
            sisa_stok=50,
            tanggal_kedaluwarsa="2026-12-21",
            penjualan_14_hari=[10] * 14,
            hari_ini=acuan,
        )
        self.assertEqual(hasil["sisa_hari"], 20)
        self.assertEqual(hasil["skor_risiko"], 0)
        self.assertEqual(hasil["status"], "hijau")

    def test_skor_risiko_expired(self):
        acuan = date(2026, 12, 10)
        hasil = hitung_skor_risiko(
            sisa_stok=30,
            tanggal_kedaluwarsa="2026-12-10",
            penjualan_14_hari=[5] * 14,
            hari_ini=acuan,
        )
        self.assertEqual(hasil["skor_risiko"], 100)
        self.assertEqual(hasil["status"], "merah")
        self.assertEqual(hasil["sisa_hari"], 0)

    def test_skor_risiko_stok_kosong(self):
        acuan = date(2026, 12, 1)
        hasil = hitung_skor_risiko(
            sisa_stok=0,
            tanggal_kedaluwarsa="2026-12-10",
            penjualan_14_hari=[5] * 14,
            hari_ini=acuan,
        )
        self.assertEqual(hasil["skor_risiko"], 0)
        self.assertEqual(hasil["status"], "hijau")

    def test_rekomendasi_tiga_kategori_resmi(self):
        self.assertEqual(tentukan_saran("merah", 0, 10, "Tahu")["prioritas"], 3)
        self.assertIn("buang", tentukan_saran("merah", 0, 10, "Tahu")["saran"].lower())
        self.assertIn("donasi", tentukan_saran("merah", 2, 10, "Tempe")["saran"].lower())
        self.assertIn("diskon", tentukan_saran("kuning", 6, 10, "Roti")["saran"].lower())
        self.assertIn("aman", tentukan_saran("hijau", 20, 10, "Susu")["saran"].lower())

        fallback = _fallback_rekomendasi(
            [
                {"code": "B1", "nama": "Tahu", "stok": 10, "sisa_hari": 0},
                {"code": "B2", "nama": "Tempe", "stok": 15, "sisa_hari": 2},
                {"code": "B3", "nama": "Roti", "stok": 12, "sisa_hari": 6},
                {"code": "B4", "nama": "Susu", "stok": 24, "sisa_hari": 30},
            ]
        )
        jenis_set = {item["jenis"] for item in fallback["rekomendasi_tindakan"]}
        self.assertEqual(jenis_set, {"buang", "donasi", "diskon"})
        self.assertEqual(len(fallback["rekomendasi_tindakan"]), 3)

    def test_restock_perhitungan(self):
        res = hitung_restock(sisa_stok=10, penjualan_14_hari=[10] * 14, hari_target=14)
        self.assertEqual(res["rata_rata_harian"], 10.0)
        self.assertEqual(res["estimasi_habis_hari"], 1.0)
        self.assertEqual(res["saran_belanja"], 130)

        cukup = hitung_restock(sisa_stok=300, penjualan_14_hari=[5] * 14, hari_target=14)
        self.assertEqual(cukup["saran_belanja"], 0)

    def test_riwayat_riil_agregasi_bulanan(self):
        sales = [
            {"waktu": "2026-11-05T10:00:00+07:00", "items": [{"qty": 12}, {"qty": 8}]},
            {"waktu": "2026-11-12T11:00:00+07:00", "items": [{"qty": 5}]},
        ]
        purchases = [
            {"waktu": "2026-11-01T08:00:00+07:00", "items": [{"qty": 40}]},
        ]
        hasil = hitung_riwayat_riil(2026, sales=sales, purchases=purchases)
        self.assertEqual(hasil["source"], "supabase_real")
        nov = hasil["data"][10]
        self.assertEqual(nov["bulan"], "Nov")
        self.assertEqual(nov["pembelian"], 40)
        self.assertEqual(nov["penjualan"], 25)

        sim = hitung_riwayat(2026)
        self.assertEqual(sim["source"], "simulasi_fallback")
        self.assertEqual(len(sim["data"]), 12)

    def test_bangun_ringkasan_alert_harian_wib(self):
        hari_ini = today_wib()
        batches = [
            {"batch_id": "B-EXP", "produk": "Tahu", "sisa_stok": 10, "tanggal_kedaluwarsa": (hari_ini - timedelta(days=1)).isoformat()},
            {"batch_id": "B-DON", "produk": "Tempe", "sisa_stok": 15, "tanggal_kedaluwarsa": (hari_ini + timedelta(days=2)).isoformat()},
            {"batch_id": "B-DSK", "produk": "Roti", "sisa_stok": 12, "tanggal_kedaluwarsa": (hari_ini + timedelta(days=5)).isoformat()},
            {"batch_id": "B-OK", "produk": "Susu", "sisa_stok": 24, "tanggal_kedaluwarsa": (hari_ini + timedelta(days=30)).isoformat()},
        ]
        ringkasan = bangun_ringkasan_alert_harian(batches)
        self.assertEqual(ringkasan["expired_count"], 1)
        self.assertEqual(ringkasan["donasi_count"], 1)
        self.assertEqual(ringkasan["diskon_count"], 1)
        self.assertEqual(ringkasan["total_alert"], 3)
        self.assertIn("Tahu", ringkasan["pesan_html"])
        self.assertNotIn("B-OK", ringkasan["pesan_html"])


if __name__ == "__main__":
    unittest.main()
