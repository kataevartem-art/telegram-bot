import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test:dummy")
import bot
import official_schedule_reminders as reminders


class BLSReminderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db_patch = patch.object(bot, "DB_PATH", str(Path(temp.name) / "reminders.sqlite"))
        db_patch.start()
        self.addCleanup(db_patch.stop)
        bot.init_db()
        reminders.init_db(bot.connection)
        self.msg = SimpleNamespace(reply_text=AsyncMock())
        self.update = SimpleNamespace(
            effective_chat=SimpleNamespace(id=13001, type="private"),
            effective_message=self.msg
        )
        self.app = SimpleNamespace(bot=SimpleNamespace(send_message=AsyncMock()))

    async def test_opt_in_and_out(self):
        self.assertFalse(reminders.subscribed(bot.connection, 13001))
        await reminders.enable(self.update, None, bot.connection)
        self.assertTrue(reminders.subscribed(bot.connection, 13001))
        await reminders.disable(self.update, None, bot.connection)
        self.assertFalse(reminders.subscribed(bot.connection, 13001))

    async def test_release_day_sends_once_without_availability_claim(self):
        await reminders.enable(self.update, None, bot.connection)
        day = datetime(2026, 12, 16, 8, 50, tzinfo=reminders.TZ)
        count = await reminders.send_scheduled_reminders(
            self.app, bot.connection, now=day
        )
        self.assertEqual(count, 1)
        text = self.app.bot.send_message.call_args.kwargs["text"]
        self.assertIn("НЕ проверяли наличие мест", text)
        self.assertIn("НЕ подтверждение брони", text)
        self.assertIn("09:00", text)
        self.assertEqual(await reminders.send_scheduled_reminders(
            self.app, bot.connection, now=day
        ), 0)
        self.app.bot.send_message.assert_awaited_once()

    async def test_no_message_on_other_days(self):
        await reminders.enable(self.update, None, bot.connection)
        day = datetime(2026, 12, 6, 8, 50, tzinfo=reminders.TZ)
        self.assertEqual(await reminders.send_scheduled_reminders(
            self.app, bot.connection, now=day
        ), 0)
        self.app.bot.send_message.assert_not_awaited()

    async def test_no_reminders_if_never_subscribed(self):
        day = datetime(2026, 12, 1, 8, 50, tzinfo=reminders.TZ)
        self.assertEqual(await reminders.send_scheduled_reminders(
            self.app, bot.connection, now=day
        ), 0)
