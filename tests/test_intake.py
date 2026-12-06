import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from cryptography.fernet import Fernet

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test:dummy")

import bot
import applicant_intake as intake


class PrivacyGateTests(unittest.TestCase):
    def test_unconfigured_upload_is_off(self):
        with patch.dict(os.environ, {"PASSPORT_UPLOAD_ENABLED": "false"}):
            ready, reason = intake.is_ready()
            self.assertFalse(ready)
            self.assertIn("выключен", reason)

    def test_public_upload_fails_closed_without_transfer_review_and_notice(self):
        settings = {
            "PASSPORT_UPLOAD_ENABLED": "true",
            "PASSPORT_PUBLIC_INTAKE_ENABLED": "true",
            "PASSPORT_PUBLIC_PRIVACY_NOTICE_URL": "https://example.org/policy",
            "PASSPORT_TRANSFER_MECHANISM_REVIEWED": "false",
            "PASSPORT_ALLOWED_USER_IDS": "60001",
        }
        with patch.dict(os.environ, settings):
            self.assertFalse(intake.public_intake_enabled())
            self.assertFalse(intake.allowed(60002))

    def test_public_upload_requires_distinct_privacy_notice(self):
        settings = {
            "PASSPORT_UPLOAD_ENABLED": "true",
            "PASSPORT_PUBLIC_INTAKE_ENABLED": "true",
            "PASSPORT_PUBLIC_PRIVACY_NOTICE_URL": "",
            "PASSPORT_TRANSFER_MECHANISM_REVIEWED": "true",
            "PASSPORT_ALLOWED_USER_IDS": "60001",
        }
        with patch.dict(os.environ, settings):
            self.assertFalse(intake.public_intake_enabled())
            self.assertFalse(intake.allowed(60002))

    def test_validated_public_release_uses_distinct_consent_version(self):
        settings = {
            "PASSPORT_UPLOAD_ENABLED": "true",
            "PASSPORT_PUBLIC_INTAKE_ENABLED": "true",
            "PASSPORT_PUBLIC_PRIVACY_NOTICE_URL": "https://visa.example.net/public-policy",
            "PASSPORT_TRANSFER_MECHANISM_REVIEWED": "true",
            "PASSPORT_PUBLIC_LEGAL_APPROVED": "approved",
            "PASSPORT_PUBLIC_SECURITY_APPROVED": "approved",
            "PASSPORT_PUBLIC_TRANSFER_BASIS": "Documented transfer safeguards under KVKK Article 9",
            "PASSPORT_ALLOWED_USER_IDS": "60001",
        }
        with patch.dict(os.environ, settings):
            self.assertTrue(intake.public_intake_enabled())
            self.assertTrue(intake.allowed(60002))
            self.assertEqual(
                intake.consent_version(60002), intake.PUBLIC_CONSENT_VERSION
            )
            self.assertEqual(intake.consent_version(60001), intake.CONSENT_VERSION)

    def test_rejects_invalid_document_magic(self):
        self.assertFalse(intake._valid_bytes(b"badly formatted file"))
        self.assertTrue(intake._valid_bytes(b"%PDF-1.6 text"))
        self.assertTrue(intake._valid_bytes(b"\xff\xd8\xff binary"))
        self.assertTrue(intake._valid_bytes(b"\x89PNG\r\n\x1a\n binary"))


class EncryptedPassportLifecycleTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.mount = Path(self.temp.name)
        self.storage = self.mount / "passports"
        self.db = self.mount / "cases.sqlite3"
        self.env = patch.dict(os.environ, {
            "PASSPORT_UPLOAD_ENABLED": "true",
            "PASSPORT_ALLOWED_USER_IDS": "60001",
            "PASSPORT_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            "PRIVACY_NOTICE_URL": "https://example.org/notice",
            "DATA_CONTROLLER_NAME": "Demo Controller",
            "DATA_CONTROLLER_CONTACT": "privacy@example.org",
            "PASSPORT_VOLUME_MOUNT": str(self.mount),
            "PASSPORT_STORAGE_DIR": str(self.storage),
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.mount_guard = patch.object(Path, "is_mount", return_value=True)
        self.mount_guard.start()
        self.addCleanup(self.mount_guard.stop)
        self.db_patch = patch.object(bot, "DB_PATH", str(self.db))
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        bot.init_db()
        intake.init_db(bot.connection)
        self.chat = SimpleNamespace(id=60001, type="private")
        self.mock_message = SimpleNamespace(
            document=SimpleNamespace(
                mime_type="image/jpeg", file_id="dummy", file_size=27
            ),
            photo=[],
            message_id=102,
            reply_text=AsyncMock(),
        )
        self.update = SimpleNamespace(
            effective_chat=self.chat,
            effective_message=self.mock_message,
        )
        passport = b"\xff\xd8\xff one dummy passport image"
        remote = SimpleNamespace(download_as_bytearray=AsyncMock(return_value=bytearray(passport)))
        self.bot = SimpleNamespace(
            get_file=AsyncMock(return_value=remote),
            delete_message=AsyncMock(),
            send_message=AsyncMock(),
        )
        self.context = SimpleNamespace(bot=self.bot, args=[])

    async def test_another_telegram_user_is_denied_before_download(self):
        self.chat.id = 60002
        self.context.args = ["СОГЛАСЕН"]
        await intake.consent(self.update, self.context, bot.connection)
        self.assertFalse(intake.has_consent(bot.connection, self.chat.id))
        await intake.passport_upload(self.update, self.context, bot.connection)
        self.bot.get_file.assert_not_awaited()
        self.assertIsNone(intake.passport_record(bot.connection, self.chat.id))

    async def test_download_refused_without_consent(self):
        await intake.passport_upload(self.update, self.context, bot.connection)
        self.assertFalse(self.bot.get_file.called)
        self.assertIsNone(intake.passport_record(bot.connection, self.chat.id))

    async def test_consent_encrypt_store_and_delete(self):
        self.assertTrue(intake.is_ready()[0])
        self.context.args = ["СОГЛАСЕН"]
        await intake.consent(self.update, self.context, bot.connection)
        self.assertTrue(intake.has_consent(bot.connection, self.chat.id))
        await intake.passport_upload(self.update, self.context, bot.connection)
        record = intake.passport_record(bot.connection, self.chat.id)
        self.assertIsNotNone(record)
        saved = list(self.storage.iterdir())
        self.assertEqual(len(saved), 1)
        self.assertNotIn(b"dummy passport", saved[0].read_bytes())
        self.bot.delete_message.assert_awaited()
        self.bot.send_message.assert_awaited()
        intake.erase(bot.connection, self.chat.id)
        self.assertEqual(list(self.storage.iterdir()), [])
        self.assertFalse(intake.has_consent(bot.connection, self.chat.id))

    async def test_storage_maximum_rejects_new_documents(self):
        self.context.args = ["СОГЛАСЕН"]
        await intake.consent(self.update, self.context, bot.connection)
        with bot.connection() as conn:
            conn.execute(
                "INSERT INTO encrypted_passports(chat_id,path,uploaded_at,expires_at) "
                "VALUES(?,?,?,?)",
                (70001, "dummy.enc", "2026-12-06T10:00:00+00:00",
                 "2026-12-13T10:00:00+00:00"),
            )
        with patch.object(intake, "MAX_PUBLIC_DOCUMENTS", 1):
            self.assertFalse(intake.capacity_ready(bot.connection, 60001)[0])

    async def test_expiry_removes_file(self):
        self.context.args = ["СОГЛАСЕН"]
        await intake.consent(self.update, self.context, bot.connection)
        await intake.passport_upload(self.update, self.context, bot.connection)
        with bot.connection() as conn:
            conn.execute(
                "UPDATE encrypted_passports SET expires_at=? WHERE chat_id=?",
                ("2020-01-01T00:00:00+00:00", self.chat.id),
            )
        self.assertEqual(intake.expire_old_documents(bot.connection), 1)
        self.assertFalse(intake.has_consent(bot.connection, self.chat.id))
        self.assertEqual(list(self.storage.iterdir()), [])

if __name__ == "__main__":
    unittest.main()
