import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from cryptography.fernet import Fernet
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test:dummy")
import bot
import applicant_cases as cases
import applicant_intake as intake
import booking_pilot as pilot


class IndividualPassportPilotTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.storage = self.root / "passports"
        self.storage.mkdir()
        self.key = Fernet.generate_key().decode()
        env = patch.dict(os.environ, {
            "PASSPORT_UPLOAD_ENABLED": "true",
            "PASSPORT_ALLOWED_USER_IDS": "60001",
            "PASSPORT_ENCRYPTION_KEY": self.key,
            "PASSPORT_STORAGE_DIR": str(self.storage),
            "PASSPORT_VOLUME_MOUNT": str(self.root),
            "PRIVACY_NOTICE_URL": "https://example.com/pilot",
            "DATA_CONTROLLER_NAME": "Test",
            "DATA_CONTROLLER_CONTACT": "test@example.com",
        })
        env.start()
        self.addCleanup(env.stop)
        db = patch.object(bot, "DB_PATH", str(self.root / "bot.sqlite"))
        db.start()
        self.addCleanup(db.stop)
        bot.init_db()
        intake.init_db(bot.connection)
        cases.init_db(bot.connection)
        pilot.init_db(bot.connection)
        self.update = SimpleNamespace(
            effective_chat=SimpleNamespace(id=60001, type="private"),
            effective_message=SimpleNamespace(reply_text=AsyncMock())
        )
        self.context = SimpleNamespace(args=[])
        self.file = self.storage / ("1" * 32 + ".enc")
        self.file.write_bytes(Fernet(self.key.encode()).encrypt(b"\xff\xd8\xff synthetic photo"))
        with bot.connection() as conn:
            conn.execute(
                "INSERT INTO encrypted_passports(chat_id,path,uploaded_at,expires_at) "
                "VALUES(?,?,?,?)",
                (60001, str(self.file), datetime.now(timezone.utc).isoformat(),
                 (datetime.now(timezone.utc) + timedelta(days=7)).isoformat())
            )

    async def test_existing_passport_verifies_locally_without_exposing_details(self):
        self.assertTrue(pilot.encrypted_document_ready(bot.connection, 60001))
        self.assertFalse(pilot.encrypted_document_ready(bot.connection, 60002))
        cases.register(bot.connection, 60001, "Италия")
        await pilot.pilot_start(self.update, self.context, bot.connection, bot.COUNTRY_DATA)
        text = self.update.effective_message.reply_text.call_args.args[0]
        self.assertIn("Зашифрованный паспорт НАЙДЕН", text)
        self.assertNotIn("synthetic", text)
        row = pilot.get_pilot(bot.connection, 60001)
        self.assertEqual(row["status"], "AWAITING_PILOT_CONSENT")
        self.assertIsNone(row["consented_at"])

    async def test_consent_only_after_selection_and_no_fake_booking(self):
        self.context.args = ["СОГЛАСЕН"]
        await pilot.pilot_consent(self.update, self.context, bot.connection)
        self.assertIsNone(pilot.get_pilot(bot.connection, 60001))
        cases.register(bot.connection, 60001, "Греция")
        await pilot.pilot_start(self.update, self.context, bot.connection, bot.COUNTRY_DATA)
        await pilot.pilot_consent(self.update, self.context, bot.connection)
        self.assertEqual(pilot.get_pilot(bot.connection, 60001)["status"], "READY_FOR_OFFICIAL_PROVIDER_LOGIN")
        await pilot.pilot_status(self.update, self.context, bot.connection, bot.COUNTRY_DATA)
        body = self.update.effective_message.reply_text.call_args.args[0]
        self.assertIn("Подтверждённое бронирование: ❌ НЕТ", body)
        self.assertIn("Космос", body.replace("Kosmos Vize", "Космос"))

    async def test_expired_document_fails_closed(self):
        with bot.connection() as conn:
            conn.execute(
                "UPDATE encrypted_passports SET expires_at=? WHERE chat_id=?",
                ((datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(), 60001)
            )
        self.assertFalse(pilot.encrypted_document_ready(bot.connection, 60001))

    async def test_user_without_local_case_not_piloted(self):
        await pilot.pilot_start(self.update, self.context, bot.connection, bot.COUNTRY_DATA)
        self.assertIsNone(pilot.get_pilot(bot.connection, 60001))
        self.assertIn("/register", self.update.effective_message.reply_text.call_args.args[0])

    async def test_cancel_preserves_document_but_removes_pilot(self):
        cases.register(bot.connection, 60001, "Италия")
        await pilot.pilot_start(self.update, self.context, bot.connection, bot.COUNTRY_DATA)
        await pilot.pilot_cancel(self.update, self.context, bot.connection)
        self.assertIsNone(pilot.get_pilot(bot.connection, 60001))
        self.assertTrue(self.file.exists())


if __name__ == "__main__":
    unittest.main()
