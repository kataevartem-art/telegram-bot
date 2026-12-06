import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from cryptography.fernet import Fernet

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test:dummy")
import bot
import applicant_cases as cases
import applicant_intake as intake


class PublicIntakeSecurityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {
            "PASSPORT_UPLOAD_ENABLED": "true",
            "PASSPORT_ALLOWED_USER_IDS": "60001",
            "PASSPORT_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            "PRIVACY_NOTICE_URL": "https://example.com/private",
            "DATA_CONTROLLER_NAME": "Demo Controller",
            "DATA_CONTROLLER_CONTACT": "privacy@example.com",
            "PASSPORT_VOLUME_MOUNT": str(self.root),
            "PASSPORT_STORAGE_DIR": str(self.root / "passports"),
            "PASSPORT_PUBLIC_INTAKE_ENABLED": "false",
            "PASSPORT_TRANSFER_MECHANISM_REVIEWED": "false",
            "PASSPORT_PUBLIC_PRIVACY_NOTICE_URL": "",
            "PASSPORT_PUBLIC_LEGAL_APPROVED": "",
            "PASSPORT_PUBLIC_SECURITY_APPROVED": "",
            "PASSPORT_PUBLIC_TRANSFER_BASIS": "",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.is_mount = patch.object(Path, "is_mount", return_value=True)
        self.is_mount.start()
        self.addCleanup(self.is_mount.stop)
        self.db = patch.object(bot, "DB_PATH", str(self.root / "bot.sqlite"))
        self.db.start()
        self.addCleanup(self.db.stop)
        bot.init_db()
        cases.init_db(bot.connection)
        intake.init_db(bot.connection)
        self.message = SimpleNamespace(
            document=SimpleNamespace(mime_type="image/jpeg", file_id="fake", file_size=40),
            photo=[], message_id=22, reply_text=AsyncMock()
        )
        self.update = SimpleNamespace(
            effective_chat=SimpleNamespace(id=70002, type="private"),
            effective_message=self.message
        )
        blob = b"\xff\xd8\xff this is a fabricated sample passport"
        getfile = SimpleNamespace(download_as_bytearray=AsyncMock(return_value=bytearray(blob)))
        self.telegram = SimpleNamespace(
            get_file=AsyncMock(return_value=getfile),
            delete_message=AsyncMock(), send_message=AsyncMock()
        )
        self.context = SimpleNamespace(bot=self.telegram, args=[])

    def open_public_gates(self):
        os.environ.update({
            "PASSPORT_PUBLIC_INTAKE_ENABLED": "true",
            "PASSPORT_TRANSFER_MECHANISM_REVIEWED": "true",
            "PASSPORT_PUBLIC_PRIVACY_NOTICE_URL": "https://visa.example.net/public-notice",
            "PASSPORT_PUBLIC_LEGAL_APPROVED": "approved",
            "PASSPORT_PUBLIC_SECURITY_APPROVED": "approved",
            "PASSPORT_PUBLIC_TRANSFER_BASIS": "Legal-reviewed transfer safeguards documented",
        })

    async def test_default_denies_public_passport_before_download(self):
        self.assertFalse(intake.public_intake_enabled())
        await intake.passport_upload(self.update, self.context, bot.connection)
        self.telegram.get_file.assert_not_awaited()
        self.assertIsNone(intake.passport_record(bot.connection, 70002))

    async def test_each_public_security_legal_flag_is_required(self):
        self.open_public_gates()
        self.assertTrue(intake.public_intake_enabled())
        for flag in ["PASSPORT_PUBLIC_INTAKE_ENABLED",
                     "PASSPORT_TRANSFER_MECHANISM_REVIEWED",
                     "PASSPORT_PUBLIC_LEGAL_APPROVED",
                     "PASSPORT_PUBLIC_SECURITY_APPROVED",
                     "PASSPORT_PUBLIC_PRIVACY_NOTICE_URL",
                     "PASSPORT_PUBLIC_TRANSFER_BASIS"]:
            old = os.environ[flag]
            os.environ[flag] = ""
            self.assertFalse(intake.public_intake_enabled(), flag)
            os.environ[flag] = old

    async def test_public_requires_local_case_and_adult_self_consent(self):
        self.open_public_gates()
        await intake.apply(self.update, self.context, bot.connection)
        self.assertIn("/register", self.message.reply_text.call_args.args[0])
        cases.register(bot.connection, 70002, "Италия")
        await intake.apply(self.update, self.context, bot.connection)
        self.assertIn("/consent СОГЛАСЕН СВОЙ 18+", self.message.reply_text.call_args.args[0])
        self.context.args = ["СОГЛАСЕН"]
        await intake.consent(self.update, self.context, bot.connection)
        self.assertFalse(intake.has_consent(bot.connection, 70002))
        self.context.args = ["СОГЛАСЕН", "СВОЙ", "18+"]
        await intake.consent(self.update, self.context, bot.connection)
        self.assertTrue(intake.has_consent(bot.connection, 70002))
        await intake.passport_upload(self.update, self.context, bot.connection)
        self.assertTrue(intake.passport_record(bot.connection, 70002))
        saved = list((self.root / "passports").iterdir())
        self.assertEqual(len(saved), 1)
        self.assertNotIn(b"fabricated", saved[0].read_bytes())

    async def test_public_rate_limit_stops_before_second_download(self):
        self.open_public_gates()
        cases.register(bot.connection, 70002, "Испания")
        self.context.args = ["СОГЛАСЕН", "СВОЙ", "18+"]
        await intake.consent(self.update, self.context, bot.connection)
        await intake.passport_upload(self.update, self.context, bot.connection)
        await intake.passport_upload(self.update, self.context, bot.connection)
        self.telegram.get_file.assert_awaited_once()
        self.assertIn("10 минут", self.message.reply_text.call_args.args[0])

    async def test_group_cannot_upload(self):
        self.open_public_gates()
        cases.register(bot.connection, 70002, "Италия")
        self.update.effective_chat.type = "group"
        await intake.passport_upload(self.update, self.context, bot.connection)
        self.telegram.get_file.assert_not_awaited()

    async def test_case_cancel_disables_upload(self):
        self.open_public_gates()
        cases.register(bot.connection, 70002, "Италия")
        self.context.args = ["СОГЛАСЕН", "СВОЙ", "18+"]
        await intake.consent(self.update, self.context, bot.connection)
        cases.cancel(bot.connection, 70002)
        await intake.passport_upload(self.update, self.context, bot.connection)
        self.telegram.get_file.assert_not_awaited()

    async def test_erase_keeps_only_24h_abuse_metadata(self):
        self.open_public_gates()
        cases.register(bot.connection, 70002, "Италия")
        self.context.args = ["СОГЛАСЕН", "СВОЙ", "18+"]
        await intake.consent(self.update, self.context, bot.connection)
        await intake.passport_upload(self.update, self.context, bot.connection)
        intake.erase(bot.connection, 70002)
        self.assertFalse(intake.has_consent(bot.connection, 70002))
        self.assertIsNone(intake.passport_record(bot.connection, 70002))
        with bot.connection() as conn:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM passport_upload_attempts WHERE chat_id=70002"
            ).fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
