import os
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from unittest.mock import patch

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test:dummy")

import bot


class SlotNormalisationTests(unittest.TestCase):
    def setUp(self):
        self.slot = {
            "country": "Italy",
            "city": "Antalya",
            "date": "2099-02-14",
            "time": "09:30",
            "pair_available": True,
            "booking_url": "https://www.idata.com.tr/",
        }

    def test_accepts_two_person_antalya_feed(self):
        result = bot.normalise_slot(self.slot)
        self.assertIsNotNone(result)
        self.assertEqual(result["country"], "Италия")

    def test_rejects_single_appointment(self):
        self.assertIsNone(bot.normalise_slot({**self.slot, "pair_available": False}))

    def test_rejects_other_city(self):
        self.assertIsNone(bot.normalise_slot({**self.slot, "city": "Istanbul"}))

    def test_rejects_unknown_country(self):
        self.assertIsNone(bot.normalise_slot({**self.slot, "country": "Unknown"}))

    def test_rejects_invalid_date(self):
        self.assertIsNone(bot.normalise_slot({**self.slot, "date": "no-date"}))

    def test_next_spain_release_december(self):
        timestamp = datetime(2026, 12, 6, 15, 57, tzinfo=ZoneInfo("Europe/Istanbul"))
        self.assertEqual(
            bot.next_spain_opening(timestamp),
            datetime(2026, 12, 16, 9, 0, tzinfo=ZoneInfo("Europe/Istanbul")),
        )

    def test_next_spain_release_rolls_month(self):
        timestamp = datetime(2026, 12, 16, 9, 0, tzinfo=ZoneInfo("Europe/Istanbul"))
        self.assertEqual(
            bot.next_spain_opening(timestamp),
            datetime(2027, 1, 1, 9, 0, tzinfo=ZoneInfo("Europe/Istanbul")),
        )

    def test_greece_and_germany_accepted(self):
        self.assertEqual(bot.normalise_slot({**self.slot, "country": "Greece"})["country"], "Греция")
        self.assertEqual(bot.normalise_slot({**self.slot, "country": "Germany"})["country"], "Германия")

    def test_booking_url_restricts_hosts(self):
        result = bot.normalise_slot({**self.slot, "booking_url": "https://example.com/phish"})
        self.assertEqual(result["url"], bot.COUNTRY_DATA["Италия"][1])


if __name__ == "__main__":
    unittest.main()
