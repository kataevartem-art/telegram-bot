"""Offline ICAO MRZ extraction and narrow one-passport pilot safety tests."""
import json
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
import passport_pilot as pilot


SAMPLE_1 = "P<UTOERIKSSON<<ANNA<MARIA<<<<<<<<<<<<<<<<<<<"
SAMPLE_2 = "L898902C36UTO7408122F3204153ZE184226B<<<<<10"


class Td3ParserTests(unittest.TestCase):
    def test_icao_example_has_valid_core_checks(self):
        data = pilot.parse_td3(SAMPLE_1, SAMPLE_2)
        self.assertIsNotNone(data)
        self.assertEqual(data["surname_latin"], "ERIKSSON")
        self.assertEqual(data["given_names_latin"], "ANNA MARIA")
        self.assertEqual(data["passport_number"], "L898902C3")
        self.assertEqual(data["nationality"], "UTO")
        self.assertEqual(data["birth_date"], "1974-08-12")
        self.assertEqual(data["expiry_date"], "2032-04-15")

    def test_invalid_check_digit_never_stored(self):
        bad = SAMPLE_2[:9] + "0" + SAMPLE_2[10:]
        self.assertIsNone(pilot.parse_td3(SAMPLE_1, bad))
        self.assertIsNone(pilot.parse_td3(SAMPLE_1, "0" * 44))
        self.assertIsNone(pilot._mrz_from_text("not a machine-readable zone"))

    def test_masking_never_reveals_full_passport_number(self):
        data = {
            "surname_latin": "ERIKSSON", "passport_number": "L898902C3",
            "nationality": "UTO", "birth_date": "1974-08-12",
            "expiry_date": "2031-04-15",
        }
        display = pilot._redacted(data)
        self.assertNotIn("L898902C3", display)
        self.assertNotIn("ERIKSSON", display)
        self.assertNotIn("1974-08-12", display)
        self.assertIn("02C3", display)


class ExistingPilotPassportTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.storage = self.root / "passports"
        self.storage.mkdir()
        self.key = Fernet.generate_key().decode()
        self.env = patch.dict(os.environ, {
            "PASSPORT_UPLOAD_ENABLED": "true",
            "PASSPORT_ALLOWED_USER_IDS": "60001",
            "PASSPORT_ENCRYPTION_KEY": self.key,
            "PRIVACY_NOTICE_URL": "https://example.net/pilot",
            "DATA_CONTROLLER_NAME": "Pilot operator",
            "DATA_CONTROLLER_CONTACT": "pilot@example.net",
            "PASSPORT_VOLUME_MOUNT": str(self.root),
            "PASSPORT_STORAGE_DIR": str(self.storage),
            "PASSPORT_PUBLIC_INTAKE_ENABLED": "false",
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.mount = patch.object(Path, "is_mount", return_value=True)
        self.mount.start()
        self.addCleanup(self.mount.stop)
        self.db = patch.object(bot, "DB_PATH", str(self.root / "db.sqlite"))
        self.db.start()
        self.addCleanup(self.db.stop)
        bot.init_db()
        intake.init_db(bot.connection)
        pilot.init_db(bot.connection)
        cases.init_db(bot.connection)
        self.message = SimpleNamespace(reply_text=AsyncMock())
        self.update = SimpleNamespace(
            effective_chat=SimpleNamespace(id=60001, type="private"),
            effective_message=self.message
        )
        self.context = SimpleNamespace(args=[])
        self.start = datetime.now(timezone.utc).isoformat()
        self.expiry = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        self.file = self.storage / "opaque.enc"
        self.file.write_bytes(Fernet(self.key.encode()).encrypt(b"\xff\xd8\xff pilot fake JPG"))
        with bot.connection() as conn:
            conn.execute(
                "INSERT INTO encrypted_passports(chat_id,path,uploaded_at,expires_at) "
                "VALUES(?,?,?,?)",
                (60001, str(self.file), self.start, self.expiry)
            )
            conn.execute(
                "INSERT INTO passport_consents(chat_id,version,consented_at) "
                "VALUES(?,?,?)",
                (60001, intake.CONSENT_VERSION, self.start)
            )

    async def test_already_saved_doc_is_detected_without_reupload(self):
        await pilot.prepare_cmd(self.update, self.context, bot.connection)
        reply = self.message.reply_text.call_args.args[0]
        self.assertIn("зашифрованный файл", reply)
        self.assertIn("/consentmrz СОГЛАСЕН", reply)
        self.assertEqual(len(list(self.storage.iterdir())), 1)

    async def test_secondary_consent_required_before_ocr(self):
        await pilot.prepare_cmd(self.update, self.context, bot.connection)
        with bot.connection() as conn:
            count = conn.execute("SELECT COUNT(*) FROM passport_mrz_drafts").fetchone()[0]
        self.assertEqual(count, 0)
        self.context.args = ["НЕСОГЛАСЕН"]
        with patch.object(pilot, "recognize_mrz") as recognizer:
            await pilot.consent_mrz_cmd(self.update, self.context, bot.connection)
            recognizer.assert_not_called()

    async def test_local_ocr_saves_sealed_fields_not_plaintext(self):
        valid = {
            "issuing_country": "TUR", "surname_latin": "EXAMPLE",
            "given_names_latin": "FICTITIOUS", "passport_number": "A12345678",
            "nationality": "TUR", "birth_date": "1995-01-01",
            "sex": "M", "expiry_date": "2031-12-01",
            "document_type": "P", "verified_by": "ICAO_TD3_BASIC_CHECK_DIGITS",
        }
        self.context.args = ["СОГЛАСЕН"]
        with patch.object(pilot, "recognize_mrz", return_value=valid) as recognizer:
            await pilot.consent_mrz_cmd(self.update, self.context, bot.connection)
            recognizer.assert_called_once()
        _, saved = pilot._get_draft(bot.connection, 60001)
        self.assertEqual(saved[0]["passport_number"], "A12345678")
        with bot.connection() as conn:
            sealed = conn.execute(
                "SELECT encrypted_json FROM passport_mrz_drafts WHERE chat_id=60001"
            ).fetchone()[0]
        self.assertNotIn(b"A12345678", sealed)
        response = self.message.reply_text.call_args.args[0]
        self.assertNotIn("A12345678", response)
        self.assertIn("5678", response)
        await pilot.confirm_cmd(self.update, self.context, bot.connection)
        _, record = pilot._get_draft(bot.connection, 60001)
        self.assertIsNotNone(record[1])

    async def test_non_owner_cannot_decrypt_or_prepare(self):
        self.update.effective_chat.id = 60002
        with patch.object(pilot, "recognize_mrz") as recognition:
            await pilot.prepare_cmd(self.update, self.context, bot.connection)
            recognition.assert_not_called()
        self.assertIn("только владельцу", self.message.reply_text.call_args.args[0])

    async def test_erase_removes_derived_data_and_consent(self):
        self.context.args = ["СОГЛАСЕН"]
        with patch.object(pilot, "recognize_mrz", return_value={
            "surname_latin": "S", "passport_number": "EX0000001",
            "nationality": "TUR", "birth_date": "1995-01-01",
            "expiry_date": "2031-01-01",
        }):
            await pilot.consent_mrz_cmd(self.update, self.context, bot.connection)
        pilot.purge(bot.connection, 60001)
        with bot.connection() as conn:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM passport_mrz_drafts"
            ).fetchone()[0], 0)
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM passport_mrz_consents"
            ).fetchone()[0], 0)

    async def test_one_destination_uses_own_encrypted_doc_without_external_booking(self):
        self.context.args = ["Италия"]
        await pilot.pilot_cmd(self.update, self.context, bot.connection, bot.ALIASES, bot.COUNTRY_DATA)
        row = cases.get_application(bot.connection, 60001)
        self.assertIsNotNone(row)
        self.assertEqual(row["destination_country"], "Италия")
        text = self.message.reply_text.call_args.args[0]
        self.assertIn("Бронь: НЕ СОЗДАНА", text)
        self.assertIn("https://it-tr-appointment.idata.com.tr/en", text)


if __name__ == "__main__":
    unittest.main()
