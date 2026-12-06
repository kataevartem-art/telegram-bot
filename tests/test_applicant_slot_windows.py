"""Date windows are personal, optional and never imply a real booking."""
import os
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

os.environ.setdefault("TELEGRAM_BOT_TOKEN","test:dummy")

import bot
import applicant_cases as cases


class SlotWindowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        patcher=patch.object(bot,"DB_PATH",str(Path(temp.name)/"bot.db"))
        patcher.start()
        self.addCleanup(patcher.stop)
        bot.init_db()
        cases.init_db(bot.connection)
        self.message=SimpleNamespace(reply_text=AsyncMock())
        self.update=SimpleNamespace(
            effective_chat=SimpleNamespace(id=101,type="private"),
            effective_message=self.message
        )
        self.ctx=SimpleNamespace(args=[])
        self.from_day=(datetime.now(ZoneInfo("Europe/Istanbul")).date()+timedelta(days=15))
        self.to_day=self.from_day+timedelta(days=45)

    async def test_requires_individual_case(self):
        self.ctx.args=[self.from_day.isoformat(),self.to_day.isoformat()]
        await cases.slotwindow_cmd(self.update,self.ctx,bot.connection)
        self.assertIsNone(cases.get_slot_window(bot.connection,101))
        self.assertIn("/register",self.message.reply_text.call_args.args[0])

    async def test_per_user_country_scope_and_date_bounds(self):
        cases.register(bot.connection,101,"Италия")
        cases.register(bot.connection,202,"Греция")
        self.ctx.args=[self.from_day.isoformat(),self.to_day.isoformat()]
        await cases.slotwindow_cmd(self.update,self.ctx,bot.connection)
        pref=cases.get_slot_window(bot.connection,101)
        self.assertEqual(pref["earliest_day"],self.from_day.isoformat())
        self.assertEqual(pref["latest_day"],self.to_day.isoformat())
        self.assertTrue(cases.slot_date_allowed(bot.connection,101,"Италия",self.from_day.isoformat()))
        self.assertTrue(cases.slot_date_allowed(bot.connection,101,"Италия",self.to_day.isoformat()))
        self.assertFalse(cases.slot_date_allowed(bot.connection,101,"Италия",(self.from_day-timedelta(days=1)).isoformat()))
        self.assertFalse(cases.slot_date_allowed(bot.connection,101,"Италия",(self.to_day+timedelta(days=1)).isoformat()))
        self.assertTrue(cases.slot_date_allowed(bot.connection,101,"Греция",(self.to_day+timedelta(days=1)).isoformat()))
        self.assertTrue(cases.slot_date_allowed(bot.connection,202,"Греция",(self.to_day+timedelta(days=1)).isoformat()))
        await cases.application_cmd(self.update,self.ctx,bot.connection,bot.COUNTRY_DATA)
        self.assertIn(self.from_day.isoformat(),self.message.reply_text.call_args.args[0])

    async def test_validation_and_clearing(self):
        cases.register(bot.connection,101,"Италия")
        for args in [
            ["today","bad"],
            [(self.from_day-timedelta(days=200)).isoformat(),self.to_day.isoformat()],
            [self.to_day.isoformat(),self.from_day.isoformat()],
            [self.from_day.isoformat(),(self.from_day+timedelta(days=366)).isoformat()],
        ]:
            self.ctx.args=args
            await cases.slotwindow_cmd(self.update,self.ctx,bot.connection)
            self.assertIsNone(cases.get_slot_window(bot.connection,101))
        self.ctx.args=[self.from_day.isoformat(),self.to_day.isoformat()]
        await cases.slotwindow_cmd(self.update,self.ctx,bot.connection)
        await cases.clearwindow_cmd(self.update,self.ctx,bot.connection)
        self.assertIsNone(cases.get_slot_window(bot.connection,101))

    async def test_cancel_application_erases_preferences(self):
        cases.register(bot.connection,101,"Италия")
        cases.choose_slot_window(bot.connection,101,self.from_day.isoformat(),self.to_day.isoformat())
        cases.cancel(bot.connection,101)
        self.assertIsNone(cases.get_slot_window(bot.connection,101))

if __name__=="__main__":
    unittest.main()
