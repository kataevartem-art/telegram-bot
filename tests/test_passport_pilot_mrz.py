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
import applicant_intake as intake
import passport_pilot as mrz

LINE1 = "P<UTOERIKSSON<<ANNA<MARIA<<<<<<<<<<<<<<<<<<<"
LINE2 = "L898902C36UTO7408122F1204159ZE184226B<<<<<10"


class MRZVerificationTests(unittest.TestCase):
    def test_icao_td3_mrz_checksum_sample(self):
        self.assertEqual(len(LINE1), 44)
        self.assertEqual(len(LINE2), 44)
        result = mrz.parse_td3([LINE1, LINE2])
        self.assertIsNotNone(result)
        self.assertEqual(result["surname"], "ERIKSSON")
        self.assertEqual(result["given_names"], "ANNA MARIA")
        self.assertEqual(result["passport_number"], "L898902C3")

    def test_corruption_fails_closed(self):
        corrupted = LINE2[:13] + "750812" + LINE2[19:]
        self.assertIsNone(mrz.parse_td3([LINE1, corrupted]))
        self.assertIsNone(mrz.parse_td3(["NONPASSPORT", LINE2]))
        self.assertIsNone(mrz.parse_td3(["P<UTO", "123"]))


class MRZPilotApplicationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        key = Fernet.generate_key().decode()
        self.env = patch.dict(os.environ, {
            "PASSPORT_ALLOWED_USER_IDS": "60001",
            "PASSPORT_UPLOAD_ENABLED": "true",
            "PASSPORT_ENCRYPTION_KEY": key,
            "PASSPORT_STORAGE_DIR": str(self.root / "docs"),
            "PASSPORT_VOLUME_MOUNT": str(self.root),
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.db = patch.object(bot, "DB_PATH", str(self.root / "bot.sqlite"))
        self.db.start()
        self.addCleanup(self.db.stop)
        bot.init_db()
        intake.init_db(bot.connection)
        mrz.init_db(bot.connection)
        folder = self.root / "docs"
        folder.mkdir()
        self.file = folder / "example.enc"
        self.file.write_bytes(Fernet(key.encode()).encrypt(b"\xff\xd8\xff synthetic file"))
        expiry = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()
        with bot.connection() as conn:
            conn.execute(
                "INSERT INTO encrypted_passports(chat_id,path,uploaded_at,expires_at)"
                "VALUES(?,?,?,?)",
                (60001, str(self.file), datetime.now(timezone.utc).isoformat(), expiry)
            )
        self.message = SimpleNamespace(reply_text=AsyncMock())
        self.update = SimpleNamespace(
            effective_chat=SimpleNamespace(id=60001, type="private"),
            effective_message=self.message
        )
        self.context = SimpleNamespace(args=[])

    async def test_no_extraction_without_separate_consent(self):
        with patch.object(mrz, "scan_existing", side_effect=AssertionError("unwanted OCR")):
            await mrz.status(self.update, self.context, bot.connection)
        self.assertIn("/mrzconsent", self.message.reply_text.call_args.args[0])

    async def test_scan_local_encrypted_file_and_mask_number(self):
        self.context.args = ["СОГЛАСЕН"]
        await mrz.consent(self.update, self.context, bot.connection)
        self.assertTrue(mrz.has_consent(bot.connection, 60001))
        self.context.args = []
        with patch.object(mrz, "_ocr_lines", return_value=[LINE1, LINE2]):
            await mrz.status(self.update, self.context, bot.connection)
        output = self.message.reply_text.call_args.args[0]
        self.assertIn("контрольные цифры совпали", output)
        self.assertIn("********C3", output)
        self.assertNotIn("L898902C3", output)
        self.assertNotIn("ERIKSSON", output)

    async def test_recognized_fields_are_encrypted_with_source_expiry(self):
        self.context.args = ["СОГЛАСЕН"]
        await mrz.consent(self.update, self.context, bot.connection)
        self.context.args = []
        with patch.object(mrz, "_ocr_lines", return_value=[LINE1, LINE2]):
            await mrz.status(self.update, self.context, bot.connection)
        prepared = mrz.encrypted_draft(bot.connection, 60001)
        self.assertIsNotNone(prepared)
        self.assertEqual(prepared["fields"]["passport_number"], "L898902C3")
        with bot.connection() as conn:
            row = conn.execute(
                "SELECT encrypted_fields FROM passport_local_mrz_profiles "
                "WHERE chat_id=60001"
            ).fetchone()
        self.assertNotIn(b"L898902C3", row["encrypted_fields"])
        self.assertNotIn("L898902C3", self.message.reply_text.call_args.args[0])
        await mrz.acknowledge_profile(self.update, self.context, bot.connection)
        prepared = mrz.encrypted_draft(bot.connection, 60001)
        self.assertTrue(prepared["acknowledged_at"])
        self.assertIn("НЕ полная проверка", self.message.reply_text.call_args.args[0])
        await mrz.prepared_profile_status(self.update, self.context, bot.connection)
        self.assertIn("********C3", self.message.reply_text.call_args.args[0])

    async def test_source_replacement_invalidates_profile(self):
        self.context.args = ["СОГЛАСЕН"]
        await mrz.consent(self.update, self.context, bot.connection)
        self.context.args = []
        with patch.object(mrz, "_ocr_lines", return_value=[LINE1, LINE2]):
            await mrz.status(self.update, self.context, bot.connection)
        with bot.connection() as conn:
            conn.execute(
                "UPDATE encrypted_passports SET uploaded_at=? WHERE chat_id=60001",
                ((datetime.now(timezone.utc) + timedelta(seconds=5)).isoformat(),)
            )
        self.assertIsNone(mrz.encrypted_draft(bot.connection, 60001))
        mrz.prune_stale(bot.connection)
        with bot.connection() as conn:
            n = conn.execute(
                "SELECT COUNT(*) FROM passport_local_mrz_profiles WHERE chat_id=60001"
            ).fetchone()[0]
        self.assertEqual(n, 0)

    async def test_revocation_deletes_encrypted_fields_and_consent(self):
        self.context.args = ["СОГЛАСЕН"]
        await mrz.consent(self.update, self.context, bot.connection)
        self.context.args = []
        with patch.object(mrz, "_ocr_lines", return_value=[LINE1, LINE2]):
            await mrz.status(self.update, self.context, bot.connection)
        await mrz.reset(self.update, self.context, bot.connection)
        self.assertIsNone(mrz.encrypted_draft(bot.connection, 60001))
        self.assertFalse(mrz.has_consent(bot.connection, 60001))
        with bot.connection() as conn:
            n = conn.execute(
                "SELECT COUNT(*) FROM passport_local_mrz_profiles WHERE chat_id=60001"
            ).fetchone()[0]
        self.assertEqual(n, 0)

    async def test_other_user_cannot_scan_or_consent(self):
        self.update.effective_chat.id = 70002
        self.context.args = ["СОГЛАСЕН"]
        await mrz.consent(self.update, self.context, bot.connection)
        self.assertFalse(mrz.has_consent(bot.connection, 70002))
        with patch.object(mrz, "scan_existing", side_effect=AssertionError("unauthorised")):
            await mrz.status(self.update, self.context, bot.connection)
        self.assertIn("только допущенному", self.message.reply_text.call_args.args[0])

    async def test_reset_consent_does_not_delete_original(self):
        self.context.args = ["СОГЛАСЕН"]
        await mrz.consent(self.update, self.context, bot.connection)
        await mrz.reset(self.update, self.context, bot.connection)
        self.assertFalse(mrz.has_consent(bot.connection, 60001))
        self.assertTrue(self.file.exists())


if __name__ == "__main__":
    unittest.main()
