import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test:dummy")

import applicant_cases as cases
import bot


class ApplicantCaseTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.guard = patch.object(bot, "DB_PATH", str(Path(self.temp.name) / "applications.db"))
        self.guard.start()
        self.addCleanup(self.guard.stop)
        bot.init_db()
        cases.init_db(bot.connection)
        self.message = SimpleNamespace(reply_text=AsyncMock())
        self.update = SimpleNamespace(
            effective_chat=SimpleNamespace(id=10101, type="private"),
            effective_message=self.message,
        )
        self.context = SimpleNamespace(args=["Италия"])

    async def test_registration_for_any_user_with_one_case_per_account(self):
        await cases.register_cmd(
            self.update, self.context, bot.connection, bot.ALIASES, bot.COUNTRY_DATA,
        )
        result = cases.get_application(bot.connection, 10101)
        self.assertIsNotNone(result)
        self.assertEqual(result["destination_country"], "Италия")
        self.assertEqual(result["state"], "LOCAL_REGISTRATION")
        self.assertTrue(result["application_id"].startswith("VSA-"))
        self.assertIn("ВНУТРЕННЯЯ", self.message.reply_text.call_args.args[0])
        self.assertIn("НЕ ПОДКЛЮЧЕНЫ", self.message.reply_text.call_args.args[0])

        self.message.reply_text.reset_mock()
        self.context.args = ["Греция"]
        await cases.register_cmd(
            self.update, self.context, bot.connection, bot.ALIASES, bot.COUNTRY_DATA,
        )
        self.assertEqual(
            cases.get_application(bot.connection, 10101)["destination_country"],
            "Италия",
        )
        self.assertIn("уже создана", self.message.reply_text.call_args.args[0])

        self.update.effective_chat.id = 20202
        await cases.register_cmd(
            self.update, self.context, bot.connection, bot.ALIASES, bot.COUNTRY_DATA,
        )
        self.assertEqual(
            cases.get_application(bot.connection, 20202)["destination_country"],
            "Греция",
        )
        self.assertEqual(
            cases.get_application(bot.connection, 10101)["destination_country"],
            "Италия",
        )

    async def test_invalid_countries_do_not_write_application(self):
        self.context.args = ["Франция"]
        await cases.register_cmd(
            self.update, self.context, bot.connection, bot.ALIASES, bot.COUNTRY_DATA,
        )
        self.assertIsNone(cases.get_application(bot.connection, 10101))
        self.assertIn("В НАШЕМ сервисе", self.message.reply_text.call_args.args[0])

    async def test_public_status_never_fakes_confirmation(self):
        cases.register(bot.connection, 10101, "Италия")
        await cases.application_cmd(
            self.update, self.context, bot.connection, bot.COUNTRY_DATA,
        )
        message = self.message.reply_text.call_args.args[0]
        self.assertIn("Бронирование: НЕ ВЫПОЛНЕНО", message)
        self.assertIn("Официальная очередь: НЕ ПОДКЛЮЧЕНА", message)
        self.assertIn("https://it-tr-appointment.idata.com.tr/en", message)

    async def test_cancellation_deletes_only_own_case(self):
        cases.register(bot.connection, 10101, "Италия")
        cases.register(bot.connection, 20202, "Греция")
        await cases.cancel_cmd(self.update, self.context, bot.connection)
        self.assertIsNone(cases.get_application(bot.connection, 10101))
        self.assertIsNotNone(cases.get_application(bot.connection, 20202))
        self.assertIn("удалена", self.message.reply_text.call_args.args[0])

    async def test_group_cannot_register(self):
        self.update.effective_chat.type = "group"
        await cases.register_cmd(
            self.update, self.context, bot.connection, bot.ALIASES, bot.COUNTRY_DATA,
        )
        self.assertIsNone(cases.get_application(bot.connection, 10101))
