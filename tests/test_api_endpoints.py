"""Integration API tests menggunakan FastAPI TestClient pada direktori data terisolasi."""

from __future__ import annotations

import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import backend.storage as storage_mod
from backend.security import login_tracker
from main import app

# 1x1 pixel PNG valid
TINY_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


class TestApiEndpoints(unittest.TestCase):
    def setUp(self):
        login_tracker.clear()
        self.tmpdir = tempfile.TemporaryDirectory()
        tmp_path = Path(self.tmpdir.name)
        self.orig_dampak = storage_mod.DAMPAK_PANGAN_FILE
        self.orig_batches = storage_mod.BATCHES_STATE_FILE
        self.orig_sched = storage_mod.SCHEDULER_CONFIG_FILE
        self.orig_supa_url = storage_mod.SUPABASE_URL
        self.orig_supa_key = storage_mod.SUPABASE_KEY

        storage_mod.DAMPAK_PANGAN_FILE = tmp_path / "dampak_pangan.json"
        storage_mod.BATCHES_STATE_FILE = tmp_path / "batches_state.json"
        storage_mod.SCHEDULER_CONFIG_FILE = tmp_path / "scheduler_config.json"
        # Matikan panggilan jaringan Supabase sungguhan selama unit test
        storage_mod.SUPABASE_URL = ""
        storage_mod.SUPABASE_KEY = ""

        self.client = TestClient(app)

    def tearDown(self):
        storage_mod.DAMPAK_PANGAN_FILE = self.orig_dampak
        storage_mod.BATCHES_STATE_FILE = self.orig_batches
        storage_mod.SCHEDULER_CONFIG_FILE = self.orig_sched
        storage_mod.SUPABASE_URL = self.orig_supa_url
        storage_mod.SUPABASE_KEY = self.orig_supa_key
        self.tmpdir.cleanup()

    def _login_and_get_token(self, username: str, password: str, role: str) -> str:
        res = self.client.post(
            "/login",
            json={"username": username, "password": password, "role": role},
        )
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertIn("access_token", data)
        return data["access_token"]

    def test_health_and_frontend_entrypoints(self):
        res_health = self.client.get("/api/health")
        self.assertEqual(res_health.status_code, 200)
        self.assertEqual(res_health.json()["versi"], "2.0.0")
        self.assertIn("waktu_wib", res_health.json())

        res_root = self.client.get("/")
        self.assertEqual(res_root.status_code, 200)
        self.assertIn("manifest.json", res_root.text)

        res_legacy = self.client.get("/Freshlog.html", follow_redirects=False)
        self.assertEqual(res_legacy.status_code, 301)
        self.assertEqual(res_legacy.headers["location"], "/")

    def test_auth_jwt_and_rbac_enforcement(self):
        admin_token = self._login_and_get_token("admin", "123", "admin")
        staff_token = self._login_and_get_token("staf1", "123", "staff")

        # /auth/me valid
        me_res = self.client.get("/auth/me", headers={"Authorization": f"Bearer {admin_token}"})
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.json()["user"]["role"], "admin")

        # Token rusak -> 401
        bad_me = self.client.get("/auth/me", headers={"Authorization": "Bearer token.tidak.valid"})
        self.assertEqual(bad_me.status_code, 401)

        # Role mismatch saat login -> 403
        mismatch = self.client.post(
            "/login",
            json={"username": "staf1", "password": "123", "role": "admin"},
        )
        self.assertEqual(mismatch.status_code, 403)

        # Endpoint Admin-only (/notifikasi/jadwal POST) menolak staff dengan 403
        staff_post = self.client.post(
            "/notifikasi/jadwal",
            headers={"Authorization": f"Bearer {staff_token}"},
            json={"enabled": True, "chat_id": "12345", "hour_wib": 7},
        )
        self.assertEqual(staff_post.status_code, 403)

        # Admin diizinkan menyimpan jadwal otomatis
        admin_post = self.client.post(
            "/notifikasi/jadwal",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"enabled": True, "chat_id": "123456789", "hour_wib": 8},
        )
        self.assertEqual(admin_post.status_code, 200)
        self.assertEqual(admin_post.json()["jadwal"]["hour_wib"], 8)

    def test_inventory_risiko_restock_riwayat(self):
        r1 = self.client.post(
            "/risiko",
            json={
                "batch_id": "BTC-TEST-1",
                "produk": "Susu UHT 1L",
                "sisa_stok": 24,
                "tanggal_kedaluwarsa": "2026-12-25",
                "penjualan_14_hari": [4] * 14,
            },
        )
        self.assertEqual(r1.status_code, 200)
        self.assertIn("skor_risiko", r1.json())

        r2 = self.client.post(
            "/restock",
            json={
                "produk": "Susu UHT 1L",
                "sisa_stok": 10,
                "penjualan_14_hari": [5] * 14,
                "hari_target": 14,
            },
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["saran_belanja"], 60)

        r3 = self.client.get("/riwayat?tahun=2026")
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(len(r3.json()["data"]), 12)

        r3_bad = self.client.get("/riwayat?tahun=1990")
        self.assertEqual(r3_bad.status_code, 400)

    def test_dampak_pangan_idempotency(self):
        admin_token = self._login_and_get_token("admin", "123", "admin")
        headers = {"Authorization": f"Bearer {admin_token}"}

        payload = {
            "batch_id": "BTC-IDEMP-01",
            "produk": "Roti Tawar",
            "aksi": "DONASI",
            "qty_kg": 12,
            "nilai_rupiah": 150000,
            "user_id": "admin",
        }
        first = self.client.post("/dampak-pangan/catat-aksi-akhir", headers=headers, json=payload)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["record"]["tipe"], "TERSELAMATKAN")

        # Pengulangan aksi pada batch yang sama wajib ditolak (400 idempotent)
        second = self.client.post("/dampak-pangan/catat-aksi-akhir", headers=headers, json=payload)
        self.assertEqual(second.status_code, 400)

        listed = self.client.get("/dampak-pangan/list")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.json()["data"]), 1)

    def test_baca_nota_rejects_bad_mime_and_handles_fallback_without_timedelta_crash(self):
        admin_token = self._login_and_get_token("admin", "123", "admin")
        headers = {"Authorization": f"Bearer {admin_token}"}

        # Format file salah -> 400
        bad_file = self.client.post(
            "/baca-nota",
            headers=headers,
            files={"file": ("doc.txt", b"hello", "text/plain")},
        )
        self.assertEqual(bad_file.status_code, 400)

        # Simulasikan Gemini Vision mengembalikan respons kosong -> harus fallback rapi tanpa NameError
        with patch("backend.routers.ai._call_gemini_vision_sync", return_value=({"candidates": []}, "gemini-test", None)):
            ok_fallback = self.client.post(
                "/baca-nota",
                headers=headers,
                files={"file": ("nota.png", TINY_PNG_BYTES, "image/png")},
            )
        self.assertEqual(ok_fallback.status_code, 200, ok_fallback.text)
        body = ok_fallback.json()
        self.assertEqual(body["mode"], "fallback_vision")
        self.assertTrue(len(body["items"]) >= 1)
        self.assertIn("warning", body)

    def test_rekomendasi_ai_and_digest_preview(self):
        admin_token = self._login_and_get_token("admin", "123", "admin")
        headers = {"Authorization": f"Bearer {admin_token}"}

        with patch("backend.routers.ai.GEMINI_API_KEY", ""), patch.dict("os.environ", {"GEMINI_API_KEY": ""}, clear=False):
            rec = self.client.post(
                "/rekomendasi-ai",
                headers=headers,
                json={
                    "batches": [
                        {"code": "BTC-1", "name": "Tahu", "stock": 10, "expiry_date": "2026-12-01", "sisa_hari": 0}
                    ]
                },
            )
        self.assertEqual(rec.status_code, 200)
        self.assertEqual(rec.json()["rekomendasi_tindakan"][0]["jenis"], "buang")

        digest = self.client.post(
            "/notifikasi/kirim-ringkasan-harian",
            headers=headers,
            json={"chat_id": "", "batches": []},
        )
        self.assertEqual(digest.status_code, 200)
        self.assertIn("ringkasan", digest.json())


if __name__ == "__main__":
    unittest.main()
