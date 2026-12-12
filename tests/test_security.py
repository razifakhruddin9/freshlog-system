"""Unit tests untuk keamanan FreshLog: Scrypt hashing, JWT HS256, & per-(IP, username) brute-force."""

from __future__ import annotations

import time
import unittest

from fastapi import HTTPException

from backend.security import (
    check_brute_force,
    create_access_token,
    decode_access_token,
    hash_password,
    login_tracker,
    reset_failed_attempts,
    track_failed_attempt,
    verify_password,
)


class TestSecurityModule(unittest.TestCase):
    def setUp(self):
        login_tracker.clear()

    def test_scrypt_password_hashing_and_verification(self):
        h1 = hash_password("rahasiaKu#2026")
        h2 = hash_password("rahasiaKu#2026")
        self.assertTrue(h1.startswith("scrypt$"))
        self.assertNotEqual(h1, h2)  # salt unik setiap hashing
        self.assertTrue(verify_password("rahasiaKu#2026", h1))
        self.assertFalse(verify_password("salah123", h1))

    def test_jwt_create_decode_and_tamper_rejection(self):
        token = create_access_token(username="admin", role="admin", nama="Admin Toko", expires_minutes=60)
        payload = decode_access_token(token)
        self.assertEqual(payload["sub"], "admin")
        self.assertEqual(payload["role"], "admin")
        self.assertGreater(payload["exp"], int(time.time()))

        # Ubah karakter terakhir signature -> wajib gagal 401
        tampered = token[:-2] + ("AA" if not token.endswith("AA") else "BB")
        with self.assertRaises(HTTPException) as ctx:
            decode_access_token(tampered)
        self.assertEqual(ctx.exception.status_code, 401)

    def test_brute_force_scoped_per_ip_and_user_without_global_dos(self):
        for i in range(4):
            attempts = track_failed_attempt("admin", "10.0.0.1")
            self.assertEqual(attempts, i + 1)

        with self.assertRaises(HTTPException) as ctx:
            track_failed_attempt("admin", "10.0.0.1")
        self.assertEqual(ctx.exception.status_code, 429)

        # Pasangan (10.0.0.1, admin) terkunci
        with self.assertRaises(HTTPException) as ctx2:
            check_brute_force("admin", "10.0.0.1")
        self.assertEqual(ctx2.exception.status_code, 429)

        # Pengguna lain atau IP lain TIDAK ikut terblokir (anti-DoS)
        check_brute_force("staf1", "10.0.0.1")
        check_brute_force("admin", "10.0.0.2")

        # Reset membuka kembali blokir
        reset_failed_attempts("admin", "10.0.0.1")
        check_brute_force("admin", "10.0.0.1")


if __name__ == "__main__":
    unittest.main()
