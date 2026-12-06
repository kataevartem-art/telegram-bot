"""Public passport intake must never open by default or bypass legal gates."""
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


class PublicPassportIntakeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {
            "PASSPORT_UPLOAD_ENABLED": "true",
            "PASSPORT_ALLOWED_USER_IDS": "60001",
            "PASSPORT_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            "PRIVACY_NOTICE_URL": "https://example.org/private",
            "DATA_CONTROLLER_NAME": "Demo Controller",
            "DATA_CONTROLLER_CONTACT": "privacy@example.org",
            "PASSPORT_VOLUME_MOUNT": str(self.root),
            "PASSPORT_STORAGE_DIR": str(self.root / "passports"),
            "PASSPORT_PUBLIC_ENABLED": "false",
            "PASSPORT_PUBLIC_LEGAL_APPROVED": "",
            "PASSPORT_PUBLIC_SECURITY_APPROVED": "",
            "PASSPORT_PUBLIC_PRIVACY_URL": "",
            "PASSPORT_PUBLIC_TRANSFER_BASIS": "",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.mount_guard = patch.object(Path, "is_mount", return_value=True)
        self.mount_guard.start()
        self.addCleanup(self.mount_guard.stop)
        self.db_patch = patch.object(bot, "DB_PATH", str(self.root / "bot.db"))
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        bot.init_db()
        intake.init_db(bot.connection)
        cases.init_db(bot.connection)
        self.message = SimpleNamespace(
            document=SimpleNamespace(mime_type="image/jpeg", file_id="passport", file_size=60),
            photo=[], message_id=123, reply_text=AsyncMock()
        )
        self.update = SimpleNamespace(
            effective_chat=SimpleNamespace(id=70002, type="private"),
            effective_message=self.message,
        )
        data = b"\xff\xd8\xff example synthetic test file"
        remote = SimpleNamespace(download_as_bytearray=AsyncMock(return_value=bytearray(data)))
        self.bot = SimpleNamespace(
            get_file=AsyncMock(return_value=remote),
            delete_message=AsyncMock(),
            send_message=AsyncMock(),
        )
        self.context = SimpleNamespace(bot=self.bot, args=[])

    def enable_public_for_test(self):
        os.environ.update({
            "PASSPORT_PUBLIC_ENABLED": "true",
            "PASSPORT_PUBLIC_LEGAL_APPROVED": "approved",
            "PASSPORT_PUBLIC_SECURITY_APPROVED": "approved",
            "PASSPORT_PUBLIC_PRIVACY_URL": "https://visa.example.org/public-notice",
            "PASSPORT_PUBLIC_TRANSFER_BASIS": "Reviewed standard contractual safeguards",
        })

    async def test_public_user_denied_by_default(self):
        self.assertIsNone(intake.access_mode(70002))
        await intake.passport_upload(self.update, self.context, bot.connection)
        self.bot.get_file.assert_not_awaited()
        self.assertIsNone(intake.passport_record(bot.connection, 70002))

    async def test_public_requires_independent_legal_security_privacy_gates(self):
        os.environ["PASSPORT_PUBLIC_ENABLED"] = "true"
        self.assertFalse(intake.public_launch_ready()[0])
        os.environ["PASSPORT_PUBLIC_LEGAL_APPROVED"] = "approved"
        self.assertFalse(intake.public_launch_ready()[0])
        os.environ["PASSPORT_PUBLIC_SECURITY_APPROVED"] = "approved"
        self.assertFalse(intake.public_launch_ready()[0])
        os.environ["PASSPORT_PUBLIC_PRIVACY_URL"] = "https://visa.example.org/public-notice"
        self.assertFalse(intake.public_launch_ready()[0])
        os.environ["PASSPORT_PUBLIC_TRANSFER_BASIS"] = "Reviewed standard contractual safeguards"
        self.assertTrue(intake.public_launch_ready()[0])
        self.assertEqual(intake.access_mode(70002), "public")

    async def test_public_requires_registered_case_and_self_attestation(self):
        self.enable_public_for_test()
        await intake.apply(self.update, self.context, bot.connection)
        self.assertIn("/register", self.message.reply_text.call_args.args[0])
        self.context.args = ["СОГЛАСЕН", "СВОЙ", "18+"]
        await intake.consent(self.update, self.context, bot.connection)
        self.assertFalse(intake.has_consent(bot.connection, 70002, "public"))

        cases.register(bot.connection, 70002, "Италия")
        await intake.apply(self.update, self.context, bot.connection)
        self.assertIn("/consent СОГЛАСЕН СВОЙ 18+", self.message.reply_text.call_args.args[0])
        self.context.args = ["СОГЛАСЕН"]
        await intake.consent(self.update, self.context, bot.connection)
        self.assertFalse(intake.has_consent(bot.connection, 70002, "public"))
        self.context.args = ["СОГЛАСЕН", "СВОЙ", "18+"]
        await intake.consent(self.update, self.context, bot.connection)
        self.assertTrue(intake.has_consent(bot.connection, 70002, "public"))
        await intake.passport_upload(self.update, self.context, bot.connection)
        self.assertIsNotNone(intake.passport_record(bot.connection, 70002))
        self.assertEqual(len(list((self.root / "passports").iterdir())), 1)
        self.assertNotIn(b"synthetic", list((self.root / "passports").iterdir())[0].read_bytes())

    async def test_public_rate_limit_before_download(self):
        self.enable_public_for_test()
        cases.register(bot.connection, 70002, "Италия")
        self.context.args = ["СОГЛАСЕН", "СВОЙ", "18+"]
        await intake.consent(self.update, self.context, bot.connection)
        await intake.passport_upload(self.update, self.context, bot.connection)
        await intake.passport_upload(self.update, self.context, bot.connection)
        self.bot.get_file.assert_awaited_once()
        self.assertIn("10 минут", self.message.reply_text.call_args.args[0])
        self.assertEqual(len(list((self.root / "passports").iterdir())), 1)

    async def test_public_case_cancellation_blocks_new_uploads(self):
        self.enable_public_for_test()
        cases.register(bot.connection, 70002, "Греция")
        self.context.args = ["СОГЛАСЕН", "СВОЙ", "18+"]
        await intake.consent(self.update, self.context, bot.connection)
        cases.cancel(bot.connection, 70002)
        await intake.passport_upload(self.update, self.context, bot.connection)
        self.bot.get_file.assert_not_awaited()

    async def test_erasing_passport_keeps_short_anti_abuse_limit(self):
        self.enable_public_for_test()
        cases.register(bot.connection, 70002, "Греция")
        self.context.args = ["СОГЛАСЕН", "СВОЙ", "18+"]
        await intake.consent(self.update, self.context, bot.connection)
        await intake.passport_upload(self.update, self.context, bot.connection)
        intake.erase(bot.connection, 70002)
        with bot.connection() as conn:
            attempts = conn.execute(
                "SELECT COUNT(*) FROM passport_upload_attempts WHERE chat_id=70002"
            ).fetchone()[0]
        self.assertEqual(attempts, 1)
        self.assertFalse(intake.has_consent(bot.connection, 70002, "public"))


if __name__ == "__main__":
    unittest.main()
