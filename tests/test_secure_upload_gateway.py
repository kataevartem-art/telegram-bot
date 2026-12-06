"""Integration checks for synthetic-only isolated HTTPS uploader."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from cryptography.fernet import Fernet

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "secure_upload"))

import server as gateway
from tokens import mint, verify


class UploadTokenTests(unittest.TestCase):
    def setUp(self):
        self.secret = "s" * 48

    def test_expiring_scoped_tokens_and_hmac_tamper(self):
        tok = mint(self.secret, 9876, now=1000)
        self.assertEqual(verify(self.secret, tok, now=1300)["u"], 9876)
        self.assertIsNone(verify(self.secret, tok, now=1601))
        self.assertIsNone(verify(self.secret, tok[:-2] + "AA", now=1200))
        self.assertIsNone(verify("z" * 48, tok, now=1200))
        self.assertIsNone(verify(self.secret, "invalid", now=1200))


class GatewayIntegrationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {
            "UPLOAD_GATEWAY_PILOT_ENABLED": "true",
            "UPLOAD_GATEWAY_TOKEN_SECRET": "s" * 48,
            "UPLOAD_GATEWAY_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            "UPLOAD_GATEWAY_VOLUME_MOUNT": str(self.root),
            "UPLOAD_GATEWAY_STORAGE_DIR": str(self.root / "documents"),
            "UPLOAD_GATEWAY_DB": str(self.root / "upload.db")
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.mounted = patch.object(Path, "is_mount", return_value=True)
        self.mounted.start()
        self.addCleanup(self.mounted.stop)
        self.assertTrue(gateway.initialise())
        self.tok = mint("s"*48, 131313)
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=gateway.app),
            base_url="https://upload.example.test"
        )
        self.addAsyncCleanup(self.client.aclose)

    async def test_health_and_signed_form_does_not_need_telegram_passport(self):
        response = await self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["accepting"], "pilot-synthetic-only")
        response = await self.client.get("/u/" + self.tok)
        self.assertEqual(response.status_code, 200)
        self.assertIn("ВЫМЫШЛЕННЫЙ", response.text)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
        self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])

    async def test_single_success_encrypted_file_and_replay_denied(self):
        file = b"\\xff\\xd8\\xff fake synthetic image file"
        r = await self.client.post("/upload",
            data={"token": self.tok, "consent": "yes"},
            files={"document": ("synthetic.jpg", file, "image/jpeg")}
        )
        self.assertEqual(r.status_code, 200, r.text)
        encrypted = list((self.root / "documents").glob("*.enc"))
        self.assertEqual(len(encrypted), 1)
        self.assertNotIn(b"synthetic", encrypted[0].read_bytes())
        with gateway.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM issued_tokens").fetchone()[0], 1)
        response = await self.client.post("/upload",
            data={"token": self.tok, "consent": "yes"},
            files={"document": ("synthetic.jpg", file, "image/jpeg")}
        )
        self.assertIn(response.status_code, (403, 409))
        self.assertEqual(len(list((self.root / "documents").glob("*.enc"))), 1)

    async def test_without_consent_rejects_before_write(self):
        r = await self.client.post("/upload",
            data={"token": self.tok},
            files={"document": ("synthetic.jpg", b"\\xff\\xd8\\xff synthetic", "image/jpeg")}
        )
        self.assertEqual(r.status_code, 400)
        self.assertEqual(len(list((self.root / "documents").glob("*.enc"))), 0)

    async def test_invalid_token_and_plain_text_rejected(self):
        r = await self.client.post("/upload",
            data={"token": self.tok[:-2] + "AA", "consent": "yes"},
            files={"document": ("synthetic.jpg", b"\\xff\\xd8\\xff fake", "image/jpeg")}
        )
        self.assertEqual(r.status_code, 403)
        r = await self.client.post("/upload",
            data={"token": self.tok, "consent": "yes"},
            files={"document": ("synthetic.txt", b"passport 123456", "text/plain")}
        )
        self.assertEqual(r.status_code, 415)

    async def test_pilot_is_disabled_unless_explicitly_enabled(self):
        os.environ["UPLOAD_GATEWAY_PILOT_ENABLED"] = "false"
        r = await self.client.get("/healthz")
        self.assertEqual(r.json()["accepting"], False)
        r = await self.client.get("/u/" + self.tok)
        self.assertEqual(r.status_code, 503)

    async def test_expiry_deletes_ciphertext_and_database(self):
        file = b"\\xff\\xd8\\xff synthetic JPEG test"
        r = await self.client.post("/upload",
            data={"token": self.tok, "consent": "yes"},
            files={"document": ("synthetic.jpg", file, "image/jpeg")})
        self.assertEqual(r.status_code, 200, r.text)
        with gateway.connect() as conn:
            conn.execute("UPDATE documents SET expires_at='2020-01-01T00:00:00+00:00'")
        self.assertEqual(gateway.cleanup(), 1)
        self.assertEqual(len(list((self.root / "documents").glob("*.enc"))), 0)


if __name__ == "__main__":
    unittest.main()
